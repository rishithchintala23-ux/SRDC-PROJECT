"""Read the current Windows user's VirusTotal credential on demand."""

import ctypes
from ctypes import wintypes
import os

CREDENTIAL_TARGET = "SRDC/VirusTotal"


class Credential(ctypes.Structure):
    _fields_ = [
        ("flags", wintypes.DWORD), ("type", wintypes.DWORD),
        ("target", wintypes.LPWSTR), ("comment", wintypes.LPWSTR),
        ("last_written", wintypes.FILETIME), ("blob_size", wintypes.DWORD),
        ("blob", ctypes.POINTER(ctypes.c_ubyte)), ("persist", wintypes.DWORD),
        ("attribute_count", wintypes.DWORD), ("attributes", ctypes.c_void_p),
        ("alias", wintypes.LPWSTR), ("username", wintypes.LPWSTR),
    ]


def read_virustotal_key():
    if os.name != "nt":
        return None
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    read = api.CredReadW
    read.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                     ctypes.POINTER(ctypes.POINTER(Credential)))
    read.restype = wintypes.BOOL
    free = api.CredFree
    free.argtypes = (ctypes.c_void_p,)
    free.restype = None
    credential = ctypes.POINTER(Credential)()
    if not read(CREDENTIAL_TARGET, 1, 0, ctypes.byref(credential)):
        return None
    try:
        record = credential.contents
        if not record.blob or not 1 <= record.blob_size <= 512:
            return None
        raw = ctypes.string_at(record.blob, record.blob_size)
        try:
            # Windows Credential Manager passwords are normally UTF-16LE.
            return raw.decode("utf-16-le" if b"\x00" in raw else "ascii")
        except UnicodeError:
            return None
    finally:
        free(credential)
