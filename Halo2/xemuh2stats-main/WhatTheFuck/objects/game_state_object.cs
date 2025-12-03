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
        /// Reads player aim direction, not body orientation
        /// </summary>
        public static (float yaw, float pitch) get_object_facing_angles(uint object_datum)
        {
            var unit_addr = get_object_address(object_datum);

            if (unit_addr == uint.MaxValue)
                return (0f, 0f);

            try
            {
                // Try multiple known Halo 2 aim angle offsets
                // Different builds may use different offsets
                int[] yawOffsets = { 0x22C, 0x230, 0x264, 0x4A8, 0x4B0, 0x1F8, 0x200 };
                int[] pitchOffsets = { 0x230, 0x234, 0x268, 0x4AC, 0x4B4, 0x1FC, 0x204 };

                float yaw = 0f, pitch = 0f;
                bool foundValid = false;

                // Try each offset pair until we find valid data
                for (int i = 0; i < yawOffsets.Length && !foundValid; i++)
                {
                    float testYaw = Program.memory.ReadFloat(unit_addr + yawOffsets[i]);
                    float testPitch = Program.memory.ReadFloat(unit_addr + pitchOffsets[i]);

                    // Check if this looks like valid angle data (radians should be roughly -PI to PI)
                    if (!float.IsNaN(testYaw) && !float.IsNaN(testPitch) &&
                        !float.IsInfinity(testYaw) && !float.IsInfinity(testPitch) &&
                        Math.Abs(testYaw) <= 6.5f && Math.Abs(testPitch) <= 6.5f &&
                        (testYaw != 0f || testPitch != 0f)) // At least one should be non-zero
                    {
                        yaw = testYaw;
                        pitch = testPitch;
                        foundValid = true;
                    }
                }

                // Fallback to forward vector method if no valid aim angles found
                if (!foundValid)
                {
                    Vector3 forward = Program.memory.ReadStruct<Vector3>(unit_addr + 0x3C);

                    if (!float.IsNaN(forward.X) && !float.IsNaN(forward.Y) && !float.IsNaN(forward.Z) &&
                        !float.IsInfinity(forward.X) && !float.IsInfinity(forward.Y) && !float.IsInfinity(forward.Z) &&
                        (forward.X != 0f || forward.Y != 0f || forward.Z != 0f))
                    {
                        yaw = (float)Math.Atan2(forward.Y, forward.X);
                        float clampedZ = Math.Max(-1f, Math.Min(1f, forward.Z));
                        pitch = (float)Math.Asin(clampedZ);
                    }
                }

                // Final NaN check
                if (float.IsNaN(yaw)) yaw = 0f;
                if (float.IsNaN(pitch)) pitch = 0f;

                return (yaw, pitch);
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

            // Scan a wider range of offsets - look for floats that could be angles
            // Focusing on areas around 0x270 and other common unit structure locations
            int[] offsetsToCheck = {
                // Object header area
                0x30, 0x34, 0x38,  // Position
                0x3C, 0x40, 0x44,  // Forward vector
                0x48, 0x4C, 0x50,  // Up vector
                // Unit control/aim area
                0x1F4, 0x1F8, 0x1FC, 0x200, 0x204, 0x208, 0x20C, 0x210,
                0x228, 0x22C, 0x230, 0x234, 0x238, 0x23C, 0x240,
                0x260, 0x264, 0x268, 0x26C, 0x270, 0x274, 0x278, 0x27C, 0x280,
                0x284, 0x288, 0x28C, 0x290, 0x294, 0x298, 0x29C, 0x2A0,
                // Animation/state area
                0x4A0, 0x4A4, 0x4A8, 0x4AC, 0x4B0, 0x4B4, 0x4B8, 0x4BC, 0x4C0
            };

            foreach (int offset in offsetsToCheck)
            {
                try
                {
                    float value = Program.memory.ReadFloat(unit_addr + offset);
                    // Show all valid floats, not just small ones
                    if (!float.IsNaN(value) && !float.IsInfinity(value))
                    {
                        // Mark values that look like angles (between -2PI and 2PI)
                        string marker = (Math.Abs(value) <= 6.5f && value != 0f) ? " <-- angle?" : "";
                        sb.AppendLine($"0x{offset:X3}: {value:F4} ({value * 57.2958f:F1} deg){marker}");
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
                if (float.IsNaN(crouchBlend) || float.IsInfinity(crouchBlend) || crouchBlend < 0f)
                    crouchBlend = 0f;
                bool isCrouching = crouchBlend > 0.5f;

                // Airborne ticks
                short airborneTicks = Program.memory.ReadShort(unit_addr + 0x11E);
                bool isAirborne = airborneTicks > 0;

                // Velocity
                Vector3 velocity = Program.memory.ReadStruct<Vector3>(unit_addr + 0x68);
                // Validate velocity
                if (float.IsNaN(velocity.X) || float.IsNaN(velocity.Y) || float.IsNaN(velocity.Z))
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
