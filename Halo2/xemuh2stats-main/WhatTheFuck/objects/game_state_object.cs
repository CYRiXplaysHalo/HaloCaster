using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Linq;
using System.Numerics;
using System.Text;
using System.Threading.Tasks;
using WhatTheFuck.enums;
using WhatTheFuck.extensions;
using xemuh2stats;

namespace WhatTheFuck.objects
{
    public static class game_state_object
    {
        private static Dictionary<uint, long> object_address_cache = new Dictionary<uint, long>();

        public static void clear_cache()
        {
            object_address_cache.Clear();
        }

        public static long get_object_address(uint id)
        {
            if(object_address_cache.ContainsKey(id)) return object_address_cache[id];

            if (id == uint.MaxValue) return uint.MaxValue;

            try
            {
                short abs_index = (short)(id & 0xFFFF);
                var addr = Program.game_state_resolver["game_state_objects"].address + 0x4C + (0xC * abs_index) + 8;
                var t_addr = Program.memory.ReadUInt(addr);

                if (t_addr == 0) return uint.MaxValue;

                var r_addr = (long)Program.qmp.Translate(t_addr);

                // Don't cache invalid addresses
                if (r_addr <= 0) return uint.MaxValue;

                object_address_cache.Add(id, r_addr);

                return r_addr;
            }
            catch
            {
                return uint.MaxValue;
            }
        }

        public static Vector3 get_object_position(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if(unit_addr == uint.MaxValue)
                return Vector3.Zero;

            Vector3 result =
                Program.memory.ReadStruct<Vector3>(unit_addr + 0x30);

            // Validate position - Halo 2 map coordinates are typically within -500 to 500 range
            // If values are way outside this range, the address is likely invalid
            if (float.IsNaN(result.X) || float.IsNaN(result.Y) || float.IsNaN(result.Z) ||
                float.IsInfinity(result.X) || float.IsInfinity(result.Y) || float.IsInfinity(result.Z) ||
                Math.Abs(result.X) > 10000f || Math.Abs(result.Y) > 10000f || Math.Abs(result.Z) > 10000f)
            {
                return Vector3.Zero;
            }

            return result;

        }

        public static float get_object_facing_yaw(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0f;

            // Forward vector is at offset 0x3C (right after position at 0x30)
            Vector3 forward = Program.memory.ReadStruct<Vector3>(unit_addr + 0x3C);

            // Calculate yaw angle from forward vector (in radians)
            // atan2(Y, X) gives us the angle in the XY plane
            float yaw = (float)Math.Atan2(forward.Y, forward.X);

            return yaw;
        }

        public static float get_object_facing_pitch(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0f;

            // Forward vector is at offset 0x3C (right after position at 0x30)
            Vector3 forward = Program.memory.ReadStruct<Vector3>(unit_addr + 0x3C);

            // Calculate pitch angle from forward vector (in radians)
            // asin(Z) gives the angle from horizontal plane (positive = looking up, negative = looking down)
            float pitch = (float)Math.Asin(forward.Z);

            return pitch;
        }

        /// <summary>
        /// Get both yaw and pitch angles at once (more efficient than calling both separately)
        /// Reads player aim direction from discovered offsets
        /// </summary>
        public static (float yaw, float pitch) get_object_facing_angles(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return (0f, 0f);

            try
            {
                // Aim direction offsets discovered through testing:
                // 0x154 = Yaw (left/right look direction)
                // 0x64 = Pitch (up/down look, 0=level, 1.0=up, -1.0=down)
                float yaw = Program.memory.ReadFloat(unit_addr + 0x154);
                float pitch = Program.memory.ReadFloat(unit_addr + 0x64);

                // Validate values
                if (float.IsNaN(yaw) || float.IsInfinity(yaw))
                    yaw = 0f;
                if (float.IsNaN(pitch) || float.IsInfinity(pitch))
                    pitch = 0f;

                // Pitch is already in the right range (-1 to 1), convert to radians
                // asin of pitch gives us the angle in radians
                float pitchRadians = (float)Math.Asin(Math.Max(-1f, Math.Min(1f, pitch)));

                return (yaw, pitchRadians);
            }
            catch
            {
                return (0f, 0f);
            }
        }

        /// <summary>
        /// Debug function to scan for aim angle offsets - prints all float values at common offsets
        /// </summary>
        public static string debug_scan_aim_offsets(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return "Invalid unit";

            StringBuilder sb = new StringBuilder();
            sb.AppendLine($"Unit addr: 0x{unit_addr:X}");

            // Scan for unit vectors (look direction) - values between -1 and 1
            // Also scan higher offsets where aim data might be
            sb.AppendLine("--- UNIT VECTORS (look for changes when rotating) ---");

            // Scan continuously from 0x00 to 0x600 looking for potential unit vectors
            for (int offset = 0x3C; offset <= 0x600; offset += 4)
            {
                try
                {
                    float value = Program.memory.ReadFloat(unit_addr + offset);
                    if (!float.IsNaN(value) && !float.IsInfinity(value))
                    {
                        // Look for unit vector components (-1 to 1) or angles (-PI to PI)
                        bool isUnitVector = Math.Abs(value) <= 1.0f && value != 0f;
                        bool isAngle = Math.Abs(value) <= 6.5f && Math.Abs(value) > 1.0f;

                        if (isUnitVector || isAngle)
                        {
                            string type = isUnitVector ? "vec" : "ang";
                            sb.AppendLine($"0x{offset:X3}: {value:F4} [{type}]");
                        }
                    }
                }
                catch { }
            }

            return sb.ToString();
        }

        /// <summary>
        /// Get the unit's velocity vector
        /// </summary>
        public static Vector3 get_object_velocity(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return Vector3.Zero;

            // Velocity is at offset 0x68 in the object structure
            Vector3 velocity = Program.memory.ReadStruct<Vector3>(unit_addr + 0x68);

            // Validate velocity - should be reasonable game values
            if (float.IsNaN(velocity.X) || float.IsNaN(velocity.Y) || float.IsNaN(velocity.Z) ||
                float.IsInfinity(velocity.X) || float.IsInfinity(velocity.Y) || float.IsInfinity(velocity.Z) ||
                Math.Abs(velocity.X) > 100f || Math.Abs(velocity.Y) > 100f || Math.Abs(velocity.Z) > 100f)
            {
                return Vector3.Zero;
            }

            return velocity;
        }

        /// <summary>
        /// Check if unit is crouching (reads unit control flags)
        /// </summary>
        public static bool is_unit_crouching(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return false;

            try
            {
                // Unit control flags at offset 0x198, crouch is typically bit 0 or in animation state
                // Alternative: crouch state can be in animation index at 0x1C0
                // Read the crouch animation blend value at offset 0x4AC (0 = standing, 1 = crouched)
                float crouchBlend = Program.memory.ReadFloat(unit_addr + 0x4AC);
                return crouchBlend > 0.5f;
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// Check if unit is airborne (jumping or falling)
        /// </summary>
        public static bool is_unit_airborne(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return false;

            try
            {
                // Check if unit is on ground by reading the airborne ticks at offset 0x11E
                // If > 0, unit has been in the air for that many ticks
                short airborneTicks = Program.memory.ReadShort(unit_addr + 0x11E);
                return airborneTicks > 0;
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// Get all player action states at once (more efficient)
        /// </summary>
        public static (bool isCrouching, bool isAirborne, string currentWeapon) get_unit_action_states(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return (false, false, "None");

            try
            {
                // Crouch blend (0 = standing, 1 = crouched)
                float crouchBlend = Program.memory.ReadFloat(unit_addr + 0x4AC);
                bool isCrouching = crouchBlend > 0.5f;

                // Airborne ticks
                short airborneTicks = Program.memory.ReadShort(unit_addr + 0x11E);
                bool isAirborne = airborneTicks > 0;

                // Current weapon
                string currentWeapon = unit_object_get_weapon_type(object_datum).GetDisplayName();

                return (isCrouching, isAirborne, currentWeapon);
            }
            catch
            {
                return (false, false, "None");
            }
        }

        /// <summary>
        /// Get the airborne ticks count (how long unit has been in air)
        /// </summary>
        public static short get_unit_airborne_ticks(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0;

            try
            {
                return Program.memory.ReadShort(unit_addr + 0x11E);
            }
            catch
            {
                return 0;
            }
        }

        /// <summary>
        /// Get the crouch blend value (0 = standing, 1 = fully crouched)
        /// </summary>
        public static float get_unit_crouch_blend(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0f;

            try
            {
                return Program.memory.ReadFloat(unit_addr + 0x4AC);
            }
            catch
            {
                return 0f;
            }
        }

        /// <summary>
        /// Get the unit's current health (0.0 = dead, 1.0 = full health)
        /// </summary>
        public static float get_unit_health(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0f;

            try
            {
                float health = Program.memory.ReadFloat(unit_addr + 0xD8);
                // Validate the result
                if (float.IsNaN(health) || float.IsInfinity(health) || health < 0f)
                    return 0f;
                return Math.Min(health, 1f); // Cap at 1.0
            }
            catch
            {
                return 0f;
            }
        }

        /// <summary>
        /// Get the unit's current shield (0.0 = depleted, 1.0 = full, can be > 1.0 with overshield)
        /// </summary>
        public static float get_unit_shield(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0f;

            try
            {
                float shield = Program.memory.ReadFloat(unit_addr + 0xDC);
                // Validate the result - return 0 for NaN/invalid
                if (float.IsNaN(shield) || float.IsInfinity(shield) || shield < 0f)
                    return 0f;
                return shield; // Can be > 1.0 with overshield
            }
            catch
            {
                return 0f;
            }
        }

        /// <summary>
        /// Get the current weapon slot index (0-3)
        /// </summary>
        public static byte get_unit_weapon_slot(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return 0;

            try
            {
                return Program.memory.ReadByte(unit_addr + 534);
            }
            catch
            {
                return 0;
            }
        }

        /// <summary>
        /// Get the weapon inventory (4 weapon datum IDs)
        /// </summary>
        public static uint[] get_unit_weapon_inventory(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return new uint[4];

            try
            {
                uint[] inventory = new uint[4];
                for (int i = 0; i < 4; i++)
                    inventory[i] = Program.memory.ReadUInt(unit_addr + 536 + (i * 4));
                return inventory;
            }
            catch
            {
                return new uint[4];
            }
        }

        /// <summary>
        /// Get grenade counts (frag, plasma)
        /// Offset 0x31E for frag grenade count, 0x31F for plasma grenade count
        /// </summary>
        public static (byte fragGrenades, byte plasmaGrenades) get_unit_grenade_counts(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return (0, 0);

            try
            {
                // Grenade counts are typically at offset 0x31E (frag) and 0x31F (plasma)
                byte frags = Program.memory.ReadByte(unit_addr + 0x31E);
                byte plasmas = Program.memory.ReadByte(unit_addr + 0x31F);

                // Validate grenade counts - max is typically 4, 255 means invalid data
                if (frags > 8) frags = 0;
                if (plasmas > 8) plasmas = 0;

                return (frags, plasmas);
            }
            catch
            {
                return (0, 0);
            }
        }

        /// <summary>
        /// Get extended unit action states including velocity, grenades, weapon slot
        /// </summary>
        public static (bool isCrouching, bool isAirborne, short airborneTicks, float crouchBlend,
            Vector3 velocity, byte weaponSlot, byte fragGrenades, byte plasmaGrenades,
            string currentWeapon) get_unit_extended_action_states(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return (false, false, 0, 0f, Vector3.Zero, 0, 0, 0, "None");

            try
            {
                // Crouch blend (0 = standing, 1 = crouched)
                float crouchBlend = Program.memory.ReadFloat(unit_addr + 0x4AC);
                // Validate crouch blend
                if (float.IsNaN(crouchBlend) || float.IsInfinity(crouchBlend) || crouchBlend < 0f || crouchBlend > 1f)
                    crouchBlend = 0f;
                bool isCrouching = crouchBlend > 0.5f;

                // Airborne ticks
                short airborneTicks = Program.memory.ReadShort(unit_addr + 0x11E);
                // Validate airborne ticks
                if (airborneTicks < 0 || airborneTicks > 10000)
                    airborneTicks = 0;
                bool isAirborne = airborneTicks > 0;

                // Velocity
                Vector3 velocity = Program.memory.ReadStruct<Vector3>(unit_addr + 0x68);
                // Validate velocity - reject garbage values
                if (float.IsNaN(velocity.X) || float.IsNaN(velocity.Y) || float.IsNaN(velocity.Z) ||
                    float.IsInfinity(velocity.X) || float.IsInfinity(velocity.Y) || float.IsInfinity(velocity.Z) ||
                    Math.Abs(velocity.X) > 100f || Math.Abs(velocity.Y) > 100f || Math.Abs(velocity.Z) > 100f)
                    velocity = Vector3.Zero;

                // Weapon slot
                byte weaponSlot = Program.memory.ReadByte(unit_addr + 534);

                // Grenade counts
                byte frags = Program.memory.ReadByte(unit_addr + 0x31E);
                byte plasmas = Program.memory.ReadByte(unit_addr + 0x31F);
                // Validate grenade counts - max is typically 4, 255 means invalid data
                if (frags > 8) frags = 0;
                if (plasmas > 8) plasmas = 0;

                // Current weapon
                string currentWeapon = unit_object_get_weapon_type(object_datum).GetDisplayName();

                return (isCrouching, isAirborne, airborneTicks, crouchBlend,
                    velocity, weaponSlot, frags, plasmas, currentWeapon);
            }
            catch
            {
                return (false, false, 0, 0f, Vector3.Zero, 0, 0, 0, "None");
            }
        }

        public static DamageReportingType unit_object_get_weapon_type(uint unit_datum)
        {
            try
            {
                var unit_addr = get_object_address(unit_datum);

                if (unit_addr == uint.MaxValue || unit_addr <= 0)
                    return DamageReportingType.Guardians;

                var unit_inventory = new List<uint>();

                for (var i = 0; i < 4; i++)
                    unit_inventory.Add(Program.memory.ReadUInt(unit_addr + 536 + (i * 4)));

                var unit_weapon_slot = Program.memory.ReadByte(unit_addr + 534);

                if (unit_weapon_slot >= unit_inventory.Count)
                    return DamageReportingType.Guardians;

                var weapon_datum_id = unit_inventory[unit_weapon_slot];

                if (weapon_datum_id == 0 || weapon_datum_id == uint.MaxValue)
                    return DamageReportingType.Guardians;

                var weapon_addr = get_object_address(weapon_datum_id);

                if (weapon_addr == uint.MaxValue || weapon_addr <= 0)
                    return DamageReportingType.Guardians;

                var weapon_datum = Program.memory.ReadUInt(weapon_addr);

                if (weapon_datum == 0 || weapon_datum == uint.MaxValue)
                    return DamageReportingType.Guardians;

                var weapon_tag_addr = cache_file_tags.get_tag_address(weapon_datum);

                if (weapon_tag_addr == uint.MaxValue || weapon_tag_addr <= 0)
                    return DamageReportingType.Guardians;

                var barrels_addr = weapon_tag_addr + 0x2D0;
                var barrels_count = Program.memory.ReadUInt(barrels_addr);

                if (barrels_count == 0)
                {
                    DamageReportingType type = (DamageReportingType)Program.memory.ReadByte(weapon_tag_addr + 0x1FC);
                    return type;
                }
                else
                {
                    var barrels_data = Program.memory.ReadUInt(barrels_addr + 4);

                    if (barrels_data == 0)
                        return DamageReportingType.Guardians;

                    long barrel_addr = 0;

                    if (object_address_cache.ContainsKey(barrels_data))
                    {
                        barrel_addr = object_address_cache[barrels_data];
                    }
                    else
                    {
                        var t_barrel = (long)Program.qmp.Translate(barrels_data);

                        // Only cache valid addresses
                        if (t_barrel > 0)
                        {
                            object_address_cache.Add(barrels_data, t_barrel);
                            barrel_addr = t_barrel;
                        }
                        else
                        {
                            return DamageReportingType.Guardians;
                        }
                    }

                    if (barrel_addr <= 0)
                        return DamageReportingType.Guardians;

                    var barrel_projectile_datum = Program.memory.ReadUInt(barrel_addr + 0x90);

                    var projectile_addr = cache_file_tags.get_tag_address(barrel_projectile_datum);

                    if (projectile_addr == uint.MaxValue || projectile_addr <= 0)
                        return DamageReportingType.Guardians;

                    DamageReportingType type = (DamageReportingType)Program.memory.ReadByte(projectile_addr + 0x128);

                    return type;
                }
            }
            catch
            {
                return DamageReportingType.Guardians;
            }
        }
    }
}
