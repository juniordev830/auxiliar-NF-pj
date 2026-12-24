using System.Runtime.InteropServices;

namespace ControladorGastos.Data;

internal static class LocalFilePrivacy
{
    // Linux umask uses mode_t (unsigned int). Apply before creating the host or
    // opening SQLite so databases, journals and other new files inherit the mask.
    [DllImport("libc", EntryPoint = "umask")]
    private static extern uint Umask(uint mask);

    internal static void RestrictNewFiles()
    {
        if (!OperatingSystem.IsLinux()) return;
        const uint privateMask = 0x3F; // octal 077
        var previous = Umask(privateMask);
        Umask(previous | privateMask);
    }
}
