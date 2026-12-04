# Gives Ironmon Launcher shortcuts the launcher's AppUserModelID and logo, so a pinned shortcut and the running
# window share ONE taskbar icon. Usage: powershell -ExecutionPolicy Bypass -File shortcut_appid.ps1 <shortcut.lnk>...
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Paths)
$AppId = "Ironmon.Launcher"
$Icon = Join-Path (Split-Path $PSScriptRoot -Parent) "assets\icon.ico"

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class LnkAppId {
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPropertyStore {
    int GetCount(out uint c); int GetAt(uint i, out PROPERTYKEY k);
    int GetValue(ref PROPERTYKEY k, [Out] PROPVARIANT v); int SetValue(ref PROPERTYKEY k, [In] PROPVARIANT v); int Commit();
  }
  [StructLayout(LayoutKind.Sequential, Pack = 4)] public struct PROPERTYKEY { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Sequential)] public class PROPVARIANT { public ushort vt; ushort r1, r2, r3; public IntPtr p; int pad; }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHGetPropertyStoreFromParsingName(string path, IntPtr bc, int flags, ref Guid iid, out IPropertyStore ps);
  public static void Set(string lnk, string id) {
    Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
    IPropertyStore ps;
    SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, 2 /* GPS_READWRITE */, ref iid, out ps);
    PROPERTYKEY key = new PROPERTYKEY { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
    PROPVARIANT v = new PROPVARIANT { vt = 31 /* VT_LPWSTR */, p = Marshal.StringToCoTaskMemUni(id) };
    int hr = ps.SetValue(ref key, v); if (hr != 0) Marshal.ThrowExceptionForHR(hr);
    hr = ps.Commit(); if (hr != 0) Marshal.ThrowExceptionForHR(hr);
    Marshal.ReleaseComObject(ps);
  }
}
"@

$sh = New-Object -ComObject WScript.Shell
foreach ($p in $Paths) {
  if (-not (Test-Path $p)) { Write-Output "missing: $p"; continue }
  $l = $sh.CreateShortcut($p); $l.IconLocation = "$Icon,0"; $l.Save()
  [LnkAppId]::Set($p, $AppId)
  Write-Output "ok: $p"
}
