# WASAPI from PowerShell, to find out whether sound really leaves a process on this machine (dot-source it: `. .\audio.ps1`).
#   Set-AudioDevice N / Get-AudioDeviceCount   which playback device the functions below use (default -1: the default device)
#   Get-AudioEndpoint                 the default playback device: name, state, mix format
#   Get-AudioSessions                 every audio session of the default playback device: process id and name, state, peak level of that session
#   Start-Loopback / Read-Loopback / Stop-Loopback
#                                     WASAPI loopback capture of the default playback device (what the audio engine mixes for it, before the hardware):
#                                     Read-Loopback returns frames, RMS and peak since the last read (silence: 0 frames or RMS 0)
#   Play-Tone [-Seconds 2] [-Hz 440]  a sine through a WASAPI shared-mode stream of this process (does not depend on SoundPlayer or PlaySound)
# A 440 Hz tone seen in the loopback with an RMS near 0.35 of full scale while Windows' own endpoint meter (desktop.ps1 Get-AudioPeak) says 0 means the meter
# is not to be trusted; a tone not seen at all means that this process (this session, this token) cannot play.
Add-Type -TypeDefinition @"
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text; using System.Threading;
public static class Wasapi {
  [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDeviceEnumerator {
    int EnumAudioEndpoints(int flow, int mask, out IMMDeviceCollection devices); int GetDefaultAudioEndpoint(int flow, int role, out IMMDevice device); }
  [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDeviceCollection { int GetCount(out uint n); int Item(uint i, out IMMDevice d); }
  [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IMMDevice {
    int Activate(ref Guid iid, int ctx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o); int OpenPropertyStore(int a, out IPropertyStore s);
    int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id); int GetState(out int state); }
  [StructLayout(LayoutKind.Sequential, Pack = 4)] struct PROPERTYKEY { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Explicit)] struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IPropertyStore {
    int GetCount(out uint c); int GetAt(uint i, out PROPERTYKEY k); int GetValue(ref PROPERTYKEY k, out PROPVARIANT v); }
  [DllImport("ole32.dll")] static extern int PropVariantClear(ref PROPVARIANT v);
  [ComImport, Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioClient {
    int Initialize(int mode, uint flags, long duration, long period, IntPtr format, IntPtr session); int GetBufferSize(out uint n); int GetStreamLatency(out long l);
    int GetCurrentPadding(out uint n); int IsFormatSupported(int mode, IntPtr f, out IntPtr closest); int GetMixFormat(out IntPtr f); int GetDevicePeriod(out long d, out long m);
    int Start(); int Stop(); int Reset(); int SetEventHandle(IntPtr h); int GetService(ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object o); }
  [ComImport, Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioCaptureClient {
    int GetBuffer(out IntPtr data, out uint frames, out uint flags, out ulong devPos, out ulong qpc); int ReleaseBuffer(uint frames); int GetNextPacketSize(out uint n); }
  [ComImport, Guid("F294ACFC-3146-4483-A7BF-ADDCA7C260E2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioRenderClient {
    int GetBuffer(uint frames, out IntPtr data); int ReleaseBuffer(uint frames, uint flags); }
  [ComImport, Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioMeterInformation { int GetPeakValue(out float p); }
  [ComImport, Guid("87CE5498-68D6-44E5-9215-6DA47EF883D8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ISimpleAudioVolume {
    int SetMasterVolume(float l, ref Guid c); int GetMasterVolume(out float l); int SetMute(bool m, ref Guid c); int GetMute(out bool m); }
  [ComImport, Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioSessionManager2 {
    int GetAudioSessionControl(IntPtr g, uint f, out IntPtr c); int GetSimpleAudioVolume(IntPtr g, uint f, out IntPtr v); int GetSessionEnumerator(out IAudioSessionEnumerator e); }
  [ComImport, Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioSessionEnumerator {
    int GetCount(out int n); int GetSession(int i, out IAudioSessionControl2 s); }
  [ComImport, Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IAudioSessionControl2 {
    int GetState(out int s); int GetDisplayName([MarshalAs(UnmanagedType.LPWStr)] out string n); int SetDisplayName(string n, ref Guid c);
    int GetIconPath([MarshalAs(UnmanagedType.LPWStr)] out string n); int SetIconPath(string n, ref Guid c); int GetGroupingParam(out Guid g); int SetGroupingParam(ref Guid g, ref Guid c);
    int RegisterAudioSessionNotification(IntPtr n); int UnregisterAudioSessionNotification(IntPtr n);
    int GetSessionIdentifier([MarshalAs(UnmanagedType.LPWStr)] out string id); int GetSessionInstanceIdentifier([MarshalAs(UnmanagedType.LPWStr)] out string id);
    int GetProcessId(out uint pid); int IsSystemSoundsSession(); int SetDuckingPreference(bool optOut); }

  // the device the functions work on: -1 the default playback device, else the index in the list of active playback devices (`Devices`)
  public static int Device = -1;
  static IMMDevice Default() {
    var e = (IMMDeviceEnumerator)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("BCDE0395-E52F-467C-8E3D-C4579291692E"))); IMMDevice d;
    if (Device < 0) { Check(e.GetDefaultAudioEndpoint(0, 0, out d), "GetDefaultAudioEndpoint"); return d; }
    IMMDeviceCollection c; Check(e.EnumAudioEndpoints(0, 1, out c), "EnumAudioEndpoints"); Check(c.Item((uint)Device, out d), "Item"); return d; }
  public static int DeviceCount() {
    var e = (IMMDeviceEnumerator)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("BCDE0395-E52F-467C-8E3D-C4579291692E"))); IMMDeviceCollection c; e.EnumAudioEndpoints(0, 1, out c); uint n; c.GetCount(out n); return (int)n; }
  static void Check(int hr, string what) { if (hr != 0) throw new Exception(what + " failed: 0x" + hr.ToString("x8")); }
  static IAudioClient Client(IMMDevice d) { Guid iid = new Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"); object o; Check(d.Activate(ref iid, 23, IntPtr.Zero, out o), "Activate IAudioClient"); return (IAudioClient)o; }
  public class Fmt { public int Tag, Channels, Rate, Bits; public bool Float; public IntPtr Raw;
    public override string ToString() { return Rate + " Hz, " + Channels + " ch, " + Bits + " bit " + (Float ? "float" : "pcm"); } }
  static Fmt MixFormat(IAudioClient c) {
    IntPtr p; Check(c.GetMixFormat(out p), "GetMixFormat"); var f = new Fmt(); f.Raw = p;
    f.Tag = Marshal.ReadInt16(p, 0) & 0xFFFF; f.Channels = Marshal.ReadInt16(p, 2); f.Rate = Marshal.ReadInt32(p, 4); f.Bits = Marshal.ReadInt16(p, 14);
    f.Float = f.Tag == 3 || (f.Tag == 0xFFFE && Marshal.ReadInt32(p, 24) == 3);  // extensible: the first dword of the sub-format GUID is the tag
    return f; }

  public static string Endpoint() {
    var d = Default(); string id; d.GetId(out id); int st; d.GetState(out st);
    string name = "?"; IPropertyStore ps; if (d.OpenPropertyStore(0, out ps) == 0) {
      var k = new PROPERTYKEY(); k.fmtid = new Guid("a45c254e-df1c-4efd-8020-67d146a850e0"); k.pid = 14;  // PKEY_Device_FriendlyName
      PROPVARIANT v; if (ps.GetValue(ref k, out v) == 0) { if (v.vt == 31) name = Marshal.PtrToStringUni(v.p); PropVariantClear(ref v); } }
    var c = Client(d); var f = MixFormat(c);
    return name + " | " + id + " | state " + st + " (1 = active) | mix " + f; }

  public static List<string> Sessions() {
    var res = new List<string>(); var d = Default(); Guid iid = new Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"); object o;
    Check(d.Activate(ref iid, 23, IntPtr.Zero, out o), "Activate IAudioSessionManager2"); var m = (IAudioSessionManager2)o;
    IAudioSessionEnumerator en; Check(m.GetSessionEnumerator(out en), "GetSessionEnumerator"); int n; en.GetCount(out n);
    for (int i = 0; i < n; i++) { IAudioSessionControl2 s; en.GetSession(i, out s); uint pid; s.GetProcessId(out pid); int st; s.GetState(out st); float peak = 0;
      try { ((IAudioMeterInformation)s).GetPeakValue(out peak); } catch { }
      float vol = -1; bool mute = false; try { var sv = (ISimpleAudioVolume)s; sv.GetMasterVolume(out vol); sv.GetMute(out mute); } catch { }
      res.Add("pid " + pid + " state " + st + " (0 inactive, 1 active, 2 expired) volume " + vol.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture) + " muted " + mute + " peak " + peak.ToString("0.0000", System.Globalization.CultureInfo.InvariantCulture)); }
    return res; }

  // loopback capture on a thread; Read() returns what arrived since the last call
  static Thread cap; static volatile bool capStop; static object lk = new object(); static long frames, silentFrames; static double sumsq, peak; static string capError = "";
  public static void StartLoopback() {
    capStop = false; frames = silentFrames = 0; sumsq = peak = 0; capError = "";
    cap = new Thread(() => { try {
      var d = Default(); var c = Client(d); var f = MixFormat(c);
      Check(c.Initialize(0, 0x00020000, 10000000, 0, f.Raw, IntPtr.Zero), "Initialize loopback");
      Guid iid = new Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317"); object o; Check(c.GetService(ref iid, out o), "GetService capture"); var cc = (IAudioCaptureClient)o;
      Check(c.Start(), "Start loopback");
      while (!capStop) { Thread.Sleep(10); uint n; cc.GetNextPacketSize(out n);
        while (n > 0) { IntPtr data; uint fr, fl; ulong dp, q; cc.GetBuffer(out data, out fr, out fl, out dp, out q);
          int count = (int)fr * f.Channels; double ss = 0, pk = 0; bool silent = (fl & 2) != 0;
          if (!silent) for (int i = 0; i < count; i++) { double v = f.Float ? BitConverter.ToSingle(BitConverter.GetBytes(Marshal.ReadInt32(data, i * 4)), 0) : Marshal.ReadInt16(data, i * 2) / 32768.0; ss += v * v; if (Math.Abs(v) > pk) pk = Math.Abs(v); }
          lock (lk) { frames += fr; if (silent) silentFrames += fr; sumsq += ss; if (pk > peak) peak = pk; }
          cc.ReleaseBuffer(fr); cc.GetNextPacketSize(out n); } }
      c.Stop(); } catch (Exception e) { capError = e.Message; } });
    cap.IsBackground = true; cap.Start(); }
  public static string ReadLoopback() {
    lock (lk) { long fr = frames, sl = silentFrames; double rms = fr > 0 ? Math.Sqrt(sumsq / Math.Max(1, (fr - sl) * 2)) : 0, pk = peak; frames = silentFrames = 0; sumsq = peak = 0;
      return "frames=" + fr + " silent=" + sl + " rms=" + rms.ToString("0.0000", System.Globalization.CultureInfo.InvariantCulture) + " peak=" + pk.ToString("0.0000", System.Globalization.CultureInfo.InvariantCulture) + (capError != "" ? " error=" + capError : ""); } }
  public static void StopLoopback() { capStop = true; if (cap != null) cap.Join(2000); }

  public static string Tone(double seconds, double hz) {
    var d = Default(); var c = Client(d); var f = MixFormat(c);
    Check(c.Initialize(0, 0, 10000000, 0, f.Raw, IntPtr.Zero), "Initialize render");
    uint size; c.GetBufferSize(out size); Guid iid = new Guid("F294ACFC-3146-4483-A7BF-ADDCA7C260E2"); object o; Check(c.GetService(ref iid, out o), "GetService render"); var rc = (IAudioRenderClient)o;
    double phase = 0, step = 2 * Math.PI * hz / f.Rate; long total = (long)(seconds * f.Rate), done = 0;
    Action<uint> fill = (n) => { IntPtr p; Check(rc.GetBuffer(n, out p), "GetBuffer"); for (uint i = 0; i < n; i++) { double v = 0.35 * Math.Sin(phase); phase += step;
        for (int ch = 0; ch < f.Channels; ch++) { int idx = (int)i * f.Channels + ch; if (f.Float) Marshal.WriteInt32(p, idx * 4, BitConverter.ToInt32(BitConverter.GetBytes((float)v), 0)); else Marshal.WriteInt16(p, idx * 2, (short)(v * 32767)); } }
      Check(rc.ReleaseBuffer(n, 0), "ReleaseBuffer"); done += n; };
    fill(size); Check(c.Start(), "Start render");
    while (done < total) { Thread.Sleep(20); uint pad; c.GetCurrentPadding(out pad); uint room = size - pad; if (room > 0) fill((uint)Math.Min(room, total - done + 0)); }
    Thread.Sleep(300); c.Stop(); return "played " + done + " frames of " + hz + " Hz on " + f; }
}
"@
function Set-AudioDevice([int]$Index) { [Wasapi]::Device = $Index }   # -1: the default playback device (as at the start); 0..Count-1: an active playback device
function Get-AudioDeviceCount { [Wasapi]::DeviceCount() }
function Get-AudioEndpoint { [Wasapi]::Endpoint() }
function Get-AudioSessions { [Wasapi]::Sessions() }
function Start-Loopback { [Wasapi]::StartLoopback() }
function Read-Loopback { [Wasapi]::ReadLoopback() }
function Stop-Loopback { [Wasapi]::StopLoopback() }
function Play-Tone([double]$Seconds = 2, [double]$Hz = 440) { [Wasapi]::Tone($Seconds, $Hz) }
