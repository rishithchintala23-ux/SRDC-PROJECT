"""Read-only Chrome registration discovery and registry transaction fixtures."""

from dataclasses import dataclass

HOST_NAME = "com.srdc.companion"
KEY = rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}"
SLOTS = ("HKCU:32", "HKCU:64", "HKLM:32", "HKLM:64")
TARGET = "HKCU:64"


@dataclass(frozen=True)
class Registration:
    path: str | None
    string_only: bool


@dataclass(frozen=True)
class Receipt:
    before: Registration | None
    installed: Registration


def read_windows_registry():
    import winreg

    snapshot = {}
    for slot in SLOTS:
        hive, view = slot.split(":")
        root = winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        view_flag = winreg.KEY_WOW64_64KEY if view == "64" else winreg.KEY_WOW64_32KEY
        try:
            handle = winreg.OpenKey(root, KEY, 0,
                                    winreg.KEY_QUERY_VALUE | winreg.KEY_ENUMERATE_SUB_KEYS | view_flag)
        except FileNotFoundError:
            continue
        with handle:
            subkeys, values, _ = winreg.QueryInfoKey(handle)
            try:
                value, kind = winreg.QueryValueEx(handle, "")
            except FileNotFoundError:
                value, kind = None, None
            string_only = (isinstance(value, str) and kind == winreg.REG_SZ
                           and values == 1 and subkeys == 0)
            snapshot[slot] = Registration(value if isinstance(value, str) else None, string_only)
    return snapshot


def review_registry(snapshot, desired, owned=None):
    """Only a recognized receipt can support replacing an existing registration."""
    if (set(snapshot) == {"HKCU:32", TARGET}
            and snapshot["HKCU:32"] == snapshot[TARGET]):
        raise ValueError("registry_user_views_may_alias")
    if any(slot != TARGET for slot in snapshot):
        raise ValueError("registry_view_conflict")
    before = snapshot.get(TARGET)
    if before is not None and (not before.string_only or owned is None or before != owned.installed):
        raise ValueError("registry_owner_unverified")
    return Receipt(before, desired)


class SimulatedRegistry:
    """In-memory compare-and-replace adapter. No writable Windows adapter exists."""

    def __init__(self, entries=None):
        self.entries = dict(entries or {})

    def require(self, expected):
        # Compare all slots to catch appearance of a shadow registration.
        if any(slot != TARGET for slot in self.entries) or self.entries.get(TARGET) != expected:
            raise ValueError("registry_changed")

    def replace(self, expected, replacement):
        self.require(expected)
        if replacement is None:
            self.entries.pop(TARGET, None)
        else:
            self.entries[TARGET] = replacement


def simulate_registration(registry: SimulatedRegistry, desired, health_check, owned=None):
    receipt = review_registry(registry.entries, desired, owned)
    registry.replace(receipt.before, receipt.installed)
    try:
        if not health_check():
            raise ValueError("health_check_failed")
        registry.require(receipt.installed)
    except Exception:
        registry.replace(receipt.installed, receipt.before)
        raise
    return receipt


def simulate_rollback(registry: SimulatedRegistry, receipt):
    registry.replace(receipt.installed, receipt.before)


def simulate_uninstall(registry: SimulatedRegistry, receipt):
    registry.replace(receipt.installed, None)
