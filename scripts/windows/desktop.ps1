# Helpers for the console runs (dot-source it): what a person would see and hear on this machine, as numbers and a picture.
#   Save-Screen FILE.png        the whole primary screen as a PNG (what is really on the desktop: a window drawn by the game shows)
#   Get-AudioPeak               peak level 0..1 of the default playback device (Windows' own meter: sound that reaches the speakers)
#   Get-AudioPeaks              the same for every active playback device, `GUID=peak ...` (the GUIDs are under HKLM\...\MMDevices\Audio\Render)
#   Get-GameWindows PID         visible top-level windows of a process: title, size, position
#   Set-GameFocus PID [TITLE]   brings the window to the front; Send-Key NAME [HOLDMS]: a real key press (SendInput) to it
#   Get-Pads                    game controllers Windows knows (empty on the owner's machine: no pad is plugged in)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -TypeDefinition @"
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class DeskHelper {
  [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDeviceEnumerator {
    int EnumAudioEndpoints(int flow, int mask, out IMMDeviceCollection devices); int GetDefaultAudioEndpoint(int flow, int role, out IMMDevice device); }
  [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDeviceCollection {
    int GetCount(out uint n); int Item(uint i, out IMMDevice d); }
  [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDevice {
    int Activate(ref Guid iid, int ctx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o); int OpenPropertyStore(int a, out IntPtr s);
    int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id); }
  [ComImport, Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioMeterInformation {
    int GetPeakValue(out float peak); }
  public static float Peak() {
    var e = (IMMDeviceEnumerator)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("BCDE0395-E52F-467C-8E3D-C4579291692E"))); IMMDevice d; e.GetDefaultAudioEndpoint(0, 1, out d);
    Guid iid = new Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"); object o; d.Activate(ref iid, 23, IntPtr.Zero, out o);
    float p; ((IAudioMeterInformation)o).GetPeakValue(out p); return p; }
  // every active playback device: "endpoint-id=peak", so that a sound on a device other than the default is seen too
  public static List<string> Peaks() {
    var res = new List<string>(); var e = (IMMDeviceEnumerator)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("BCDE0395-E52F-467C-8E3D-C4579291692E"))); IMMDeviceCollection c; e.EnumAudioEndpoints(0, 1, out c); uint n; c.GetCount(out n);
    for (uint i = 0; i < n; i++) { IMMDevice d; c.Item(i, out d); string id; d.GetId(out id); Guid iid = new Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"); object o; d.Activate(ref iid, 23, IntPtr.Zero, out o);
      float p; ((IAudioMeterInformation)o).GetPeakValue(out p); res.Add(id.Substring(id.LastIndexOf('.') + 1) + "=" + p.ToString("0.0000", System.Globalization.CultureInfo.InvariantCulture)); }
    return res; }
  [ComImport, Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioEndpointVolume {
    int RegisterControlChangeNotify(IntPtr p); int UnregisterControlChangeNotify(IntPtr p); int GetChannelCount(out uint n);
    int SetMasterVolumeLevel(float l, ref Guid c); int SetMasterVolumeLevelScalar(float l, ref Guid c); int GetMasterVolumeLevel(out float l);
    int GetMasterVolumeLevelScalar(out float l); int SetChannelVolumeLevel(uint i, float l, ref Guid c); int SetChannelVolumeLevelScalar(uint i, float l, ref Guid c);
    int GetChannelVolumeLevel(uint i, out float l); int GetChannelVolumeLevelScalar(uint i, out float l); int SetMute([MarshalAs(UnmanagedType.Bool)] bool m, ref Guid c);
    int GetMute([MarshalAs(UnmanagedType.Bool)] out bool m); }
  // every active playback device: "endpoint-id volume=0..1 muted=True/False"
  public static List<string> Volumes() {
    var res = new List<string>(); var e = (IMMDeviceEnumerator)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("BCDE0395-E52F-467C-8E3D-C4579291692E"))); IMMDeviceCollection c; e.EnumAudioEndpoints(0, 1, out c); uint n; c.GetCount(out n);
    for (uint i = 0; i < n; i++) { IMMDevice d; c.Item(i, out d); string id; d.GetId(out id); Guid iid = new Guid("5CDF2C82-841E-4546-9722-0CF74078229A"); object o; d.Activate(ref iid, 23, IntPtr.Zero, out o);
      var v = (IAudioEndpointVolume)o; float l; bool m; v.GetMasterVolumeLevelScalar(out l); v.GetMute(out m);
      res.Add(id.Substring(id.LastIndexOf('.') + 1) + " volume=" + l.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture) + " muted=" + m); }
    return res; }
  // keyboard: the window of a process to the front, then real key events (SendInput, hardware scan codes: what SDL reads)
  [StructLayout(LayoutKind.Sequential)] struct KEYBDINPUT { public ushort vk, scan; public uint flags, time; public IntPtr extra; }
  [StructLayout(LayoutKind.Explicit, Size = 40)] struct INPUT { [FieldOffset(0)] public uint type; [FieldOffset(8)] public KEYBDINPUT ki; }
  [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint n, INPUT[] i, int size);
  [DllImport("user32.dll")] static extern uint MapVirtualKey(uint code, uint type);
  [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
  public static bool Focus(uint pid, string titlePart) {
    IntPtr found = IntPtr.Zero, partial = IntPtr.Zero;   // a window titled exactly titlePart wins: the console window of a runner is titled with its path, which contains the name
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) { var s = new StringBuilder(256); GetWindowText(h, s, 256); string t = s.ToString(); if (t == titlePart) found = h; else if (t.Contains(titlePart)) partial = h; } return true; }, IntPtr.Zero);
    if (found == IntPtr.Zero) found = partial;
    if (found == IntPtr.Zero) return false;
    BringWindowToTop(found); SetForegroundWindow(found);
    return GetForegroundWindow() == found; }
  public static uint Key(ushort vk, int holdMs) {
    ushort sc = (ushort)MapVirtualKey(vk, 0); var down = new INPUT[1]; var up = new INPUT[1];
    down[0].type = 1; down[0].ki.vk = vk; down[0].ki.scan = sc; up[0].type = 1; up[0].ki.vk = vk; up[0].ki.scan = sc; up[0].ki.flags = 2;
    uint a = SendInput(1, down, Marshal.SizeOf(typeof(INPUT))); System.Threading.Thread.Sleep(holdMs); uint b = SendInput(1, up, Marshal.SizeOf(typeof(INPUT))); return a + b; }
  delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int l, t, r, b; }
  public static List<string> Windows(uint pid) {
    var res = new List<string>();
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p); if (p == pid && IsWindowVisible(h)) { var s = new StringBuilder(256); GetWindowText(h, s, 256); RECT r; GetWindowRect(h, out r);
      res.Add(String.Format("{0} {1}x{2}+{3}+{4}", s, r.r - r.l, r.b - r.t, r.l, r.t)); } return true; }, IntPtr.Zero);
    return res; }
}
"@
function Save-Screen([string]$File) {
    try {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object Drawing.Bitmap $b.Width, $b.Height
    $g = [Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.X, $b.Y, 0, 0, $bmp.Size)
    New-Item -ItemType Directory -Force (Split-Path $File) | Out-Null
    $bmp.Save($File, [Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
    } catch { "no desktop screenshot ($($_.Exception.Message)): not in a console session" | Add-Content (Join-Path (Split-Path $File) 'screen-errors.txt') }   # headless runs from SSH have no screen
}
function Get-AudioPeak { [DeskHelper]::Peak() }
function Get-AudioVolumes { [DeskHelper]::Volumes() }   # volume and mute of every active playback device
function Get-AudioPeaks { [DeskHelper]::Peaks() -join ' ' }   # all active playback devices: endpoint GUID=peak
function Get-GameWindows([int]$ProcessId) { [DeskHelper]::Windows([uint32]$ProcessId) }
function Set-GameFocus([int]$ProcessId, [string]$Title = '') { [DeskHelper]::Focus([uint32]$ProcessId, $Title) }   # window to the foreground; true when it got it
function Send-Key([string]$Name, [int]$HoldMs = 120) { $vk = [int][Windows.Forms.Keys]::$Name; [DeskHelper]::Key([uint16]$vk, $HoldMs) }   # a key by System.Windows.Forms.Keys name (Return, A, Up ...): 2 when both events went in
function Get-Pads { Get-PnpDevice -PresentOnly -Class HIDClass, XnaComposite, XboxComposite -ErrorAction SilentlyContinue | ? { $_.FriendlyName -match 'game|xbox|controller|gamepad|joystick|dualshock|dualsense' -and $_.FriendlyName -notmatch 'consumer|system controller' } | % FriendlyName }
