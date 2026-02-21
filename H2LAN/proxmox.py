"""
proxmox.py - Proxmox VE API client for LXC container management.

Creates, starts, stops, and destroys LXC containers for dedicated
Halo 2 game servers. Each match gets its own container cloned from
a template.

Proxmox API docs: https://pve.proxmox.com/pve-docs/api-viewer/

Environment variables:
  PROXMOX_HOST       - Proxmox host (default: 10.10.10.1)
  PROXMOX_NODE       - Proxmox node name (default: pve)
  PROXMOX_TOKEN_ID   - API token ID (e.g. root@pam!halocaster)
  PROXMOX_TOKEN_SECRET - API token secret
  PROXMOX_TEMPLATE_VMID - Template CT to clone from (default: 120)
  PROXMOX_VMID_MIN   - Minimum VMID for game server CTs (default: 121)
  PROXMOX_VMID_MAX   - Maximum VMID for game server CTs (default: 130)
  PROXMOX_STORAGE    - Storage for cloned CTs (default: local)
  PROXMOX_VERIFY_SSL - Verify SSL certs (default: false, self-signed)
"""

import os
import asyncio
import logging
from typing import Optional, Dict, List

import httpx

log = logging.getLogger("h2lan.proxmox")


class ProxmoxError(Exception):
    """Proxmox API error."""
    pass


class ProxmoxClient:
    """Async Proxmox VE API client for LXC container management."""

    def __init__(self):
        self.host = os.environ.get("PROXMOX_HOST", "10.10.10.1")
        self.node = os.environ.get("PROXMOX_NODE", "pve")
        self.token_id = os.environ.get("PROXMOX_TOKEN_ID", "")
        self.token_secret = os.environ.get("PROXMOX_TOKEN_SECRET", "")
        self.template_vmid = int(os.environ.get("PROXMOX_TEMPLATE_VMID", "120"))
        self.vmid_min = int(os.environ.get("PROXMOX_VMID_MIN", "121"))
        self.vmid_max = int(os.environ.get("PROXMOX_VMID_MAX", "130"))
        self.storage = os.environ.get("PROXMOX_STORAGE", "local")
        self.verify_ssl = os.environ.get("PROXMOX_VERIFY_SSL", "false").lower() == "true"

        self.base_url = f"https://{self.host}:8006/api2/json"
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def configured(self) -> bool:
        """Check if Proxmox credentials are configured."""
        return bool(self.token_id and self.token_secret)

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            headers = {
                "Authorization": f"PVEAPIToken={self.token_id}={self.token_secret}",
            }
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=headers,
                verify=self.verify_ssl,
                timeout=30.0,
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # --- Low-level API helpers ---

    async def _get(self, path: str) -> dict:
        client = self._get_client()
        resp = await client.get(path)
        if resp.status_code != 200:
            raise ProxmoxError(f"GET {path}: {resp.status_code} {resp.text}")
        return resp.json().get("data", {})

    async def _post(self, path: str, data: dict = None) -> dict:
        client = self._get_client()
        resp = await client.post(path, data=data)
        if resp.status_code not in (200, 201):
            raise ProxmoxError(f"POST {path}: {resp.status_code} {resp.text}")
        return resp.json().get("data", {})

    async def _delete(self, path: str) -> dict:
        client = self._get_client()
        resp = await client.delete(path)
        if resp.status_code != 200:
            raise ProxmoxError(f"DELETE {path}: {resp.status_code} {resp.text}")
        return resp.json().get("data", {})

    # --- Container queries ---

    async def list_containers(self) -> List[dict]:
        """List all LXC containers on the node."""
        return await self._get(f"/nodes/{self.node}/lxc")

    async def get_container_status(self, vmid: int) -> dict:
        """Get status of a specific container."""
        return await self._get(f"/nodes/{self.node}/lxc/{vmid}/status/current")

    async def get_container_config(self, vmid: int) -> dict:
        """Get config of a specific container."""
        return await self._get(f"/nodes/{self.node}/lxc/{vmid}/config")

    async def get_container_interfaces(self, vmid: int) -> List[dict]:
        """Get network interfaces of a running container (via QEMU guest agent)."""
        try:
            return await self._get(f"/nodes/{self.node}/lxc/{vmid}/interfaces")
        except ProxmoxError:
            return []

    # --- VMID allocation ---

    async def find_available_vmid(self) -> Optional[int]:
        """Find the next available VMID in the configured range."""
        containers = await self.list_containers()
        used_vmids = {int(ct.get("vmid", 0)) for ct in containers}

        for vmid in range(self.vmid_min, self.vmid_max + 1):
            if vmid not in used_vmids:
                return vmid

        return None

    # --- Container lifecycle ---

    async def clone_container(self, new_vmid: int, hostname: str = "",
                              description: str = "") -> str:
        """Clone the template container to a new VMID.
        Returns the UPID (task ID) for tracking."""
        data = {
            "newid": str(new_vmid),
            "full": "1",  # Full clone (not linked)
        }
        if hostname:
            data["hostname"] = hostname
        if description:
            data["description"] = description

        result = await self._post(
            f"/nodes/{self.node}/lxc/{self.template_vmid}/clone",
            data=data,
        )
        # result is the UPID string for the clone task
        upid = result if isinstance(result, str) else str(result)
        log.info(f"[Proxmox] Cloning CT {self.template_vmid} -> {new_vmid} "
                 f"(task: {upid})")
        return upid

    async def wait_for_task(self, upid: str, timeout: float = 120.0,
                            poll_interval: float = 2.0) -> bool:
        """Wait for a Proxmox task to complete. Returns True if successful."""
        # Extract task components from UPID
        # UPID format: UPID:node:pid:pstart:starttime:type:id:user@realm:
        start = asyncio.get_event_loop().time()

        while True:
            elapsed = asyncio.get_event_loop().time() - start
            if elapsed > timeout:
                log.error(f"[Proxmox] Task timed out after {timeout}s: {upid}")
                return False

            try:
                status = await self._get(
                    f"/nodes/{self.node}/tasks/{upid}/status"
                )
                task_status = status.get("status", "")

                if task_status == "stopped":
                    exit_status = status.get("exitstatus", "")
                    if exit_status == "OK":
                        log.info(f"[Proxmox] Task completed: {upid}")
                        return True
                    else:
                        log.error(f"[Proxmox] Task failed: {upid} "
                                  f"exit={exit_status}")
                        return False

                # Still running
                await asyncio.sleep(poll_interval)

            except ProxmoxError as e:
                log.warning(f"[Proxmox] Task poll error: {e}")
                await asyncio.sleep(poll_interval)

    async def start_container(self, vmid: int) -> str:
        """Start a container. Returns UPID."""
        result = await self._post(
            f"/nodes/{self.node}/lxc/{vmid}/status/start"
        )
        upid = result if isinstance(result, str) else str(result)
        log.info(f"[Proxmox] Starting CT {vmid} (task: {upid})")
        return upid

    async def stop_container(self, vmid: int) -> str:
        """Stop a container. Returns UPID."""
        result = await self._post(
            f"/nodes/{self.node}/lxc/{vmid}/status/stop"
        )
        upid = result if isinstance(result, str) else str(result)
        log.info(f"[Proxmox] Stopping CT {vmid} (task: {upid})")
        return upid

    async def destroy_container(self, vmid: int, force: bool = True) -> str:
        """Destroy (delete) a container. Returns UPID."""
        path = f"/nodes/{self.node}/lxc/{vmid}"
        if force:
            path += "?force=1&purge=1"
        result = await self._delete(path)
        upid = result if isinstance(result, str) else str(result)
        log.info(f"[Proxmox] Destroying CT {vmid} (task: {upid})")
        return upid

    async def get_container_ip(self, vmid: int) -> str:
        """Get the primary IPv4 address of a running container.
        Tries the interfaces endpoint first, then falls back to config."""
        # Method 1: interfaces endpoint (requires running container)
        interfaces = await self.get_container_interfaces(vmid)
        for iface in interfaces:
            if iface.get("name") == "eth0":
                ip = iface.get("inet", "")
                if ip:
                    # Strip CIDR notation (e.g. "10.10.10.5/24" -> "10.10.10.5")
                    return ip.split("/")[0]

        # Method 2: parse from container config (net0 field)
        try:
            config = await self.get_container_config(vmid)
            net0 = config.get("net0", "")
            # net0 format: "name=eth0,bridge=vmbr0,ip=10.10.10.5/24,..."
            for part in net0.split(","):
                if part.startswith("ip="):
                    return part[3:].split("/")[0]
        except ProxmoxError:
            pass

        return ""

    # --- High-level operations ---

    async def provision_game_server(self, series_id: str,
                                    match_label: str = "") -> dict:
        """Provision a new game server container for a match.

        1. Find available VMID
        2. Clone template
        3. Start the container
        4. Wait for it to get an IP

        Returns dict with vmid, ip, status.
        """
        if not self.configured:
            raise ProxmoxError(
                "Proxmox not configured. Set PROXMOX_TOKEN_ID and "
                "PROXMOX_TOKEN_SECRET environment variables."
            )

        # 1. Find VMID
        vmid = await self.find_available_vmid()
        if vmid is None:
            raise ProxmoxError(
                f"No available VMIDs in range {self.vmid_min}-{self.vmid_max}. "
                "All game server slots are in use."
            )

        hostname = f"h2-{series_id}"
        description = f"HaloCaster game server for {match_label or series_id}"

        try:
            # 2. Clone
            clone_upid = await self.clone_container(
                vmid, hostname=hostname, description=description
            )
            clone_ok = await self.wait_for_task(clone_upid, timeout=120)
            if not clone_ok:
                raise ProxmoxError(f"Clone task failed for VMID {vmid}")

            # 3. Start
            start_upid = await self.start_container(vmid)
            start_ok = await self.wait_for_task(start_upid, timeout=60)
            if not start_ok:
                raise ProxmoxError(f"Start task failed for VMID {vmid}")

            # 4. Wait for IP (container needs a moment to get DHCP/configure network)
            ip = ""
            for attempt in range(10):
                await asyncio.sleep(3)
                ip = await self.get_container_ip(vmid)
                if ip:
                    break
                log.info(f"[Proxmox] Waiting for CT {vmid} IP... "
                         f"(attempt {attempt + 1})")

            if not ip:
                log.warning(f"[Proxmox] CT {vmid} started but no IP found")

            log.info(f"[Proxmox] Game server ready: VMID={vmid} IP={ip}")
            return {"vmid": vmid, "ip": ip, "status": "running"}

        except Exception as e:
            # Cleanup on failure: try to destroy the partially created CT
            log.error(f"[Proxmox] Provisioning failed for {series_id}: {e}")
            try:
                await self.destroy_container(vmid)
            except Exception:
                pass
            raise

    async def teardown_game_server(self, vmid: int):
        """Stop and destroy a game server container after a match ends."""
        try:
            # Stop first
            status = await self.get_container_status(vmid)
            if status.get("status") == "running":
                stop_upid = await self.stop_container(vmid)
                await self.wait_for_task(stop_upid, timeout=30)

            # Then destroy
            destroy_upid = await self.destroy_container(vmid)
            await self.wait_for_task(destroy_upid, timeout=30)
            log.info(f"[Proxmox] Game server CT {vmid} torn down")

        except ProxmoxError as e:
            log.error(f"[Proxmox] Teardown failed for CT {vmid}: {e}")
            raise

    async def get_game_servers_status(self) -> List[dict]:
        """Get status of all game server containers in the VMID range."""
        containers = await self.list_containers()
        game_servers = []
        for ct in containers:
            vmid = int(ct.get("vmid", 0))
            if self.vmid_min <= vmid <= self.vmid_max:
                game_servers.append({
                    "vmid": vmid,
                    "name": ct.get("name", ""),
                    "status": ct.get("status", ""),
                    "uptime": ct.get("uptime", 0),
                    "mem": ct.get("mem", 0),
                    "maxmem": ct.get("maxmem", 0),
                    "cpu": ct.get("cpu", 0),
                })
        return game_servers
