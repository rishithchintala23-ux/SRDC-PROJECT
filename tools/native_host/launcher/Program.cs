using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;

internal static class Program
{
    private static readonly Regex Origin = new Regex(
        @"\Achrome-extension://[a-p]{32}/\z", RegexOptions.CultureInvariant);
    private static readonly Regex Parent = new Regex(
        @"\A--parent-window=([0-9]{1,20})\z", RegexOptions.CultureInvariant);

    private static int Main(string[] args)
    {
        if (args.Length < 1 || args.Length > 2 || !Origin.IsMatch(args[0]))
            return Reject();
        if (args.Length == 2)
        {
            Match parent = Parent.Match(args[1]);
            ulong window;
            if (!parent.Success || !ulong.TryParse(parent.Groups[1].Value,
                    NumberStyles.None, CultureInfo.InvariantCulture, out window))
                return Reject();
        }

        try
        {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string runtime = Path.Combine(root, "runtime");
            string python = CheckedFile(Path.Combine(runtime, "python.exe"));
            string bootstrap = CheckedFile(Path.Combine(root, "bootstrap.py"));
            string config = CheckedFile(Path.Combine(root, "host.json"));

            // No shell, PATH lookup or untrusted forwarded switches. Chrome's
            // inherited pipes remain the child process's standard streams.
            var start = new ProcessStartInfo(python);
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WorkingDirectory = root;
            start.Arguments = "-I -S -B " + Quote(bootstrap) + " --config " +
                Quote(config) + " " + args[0] + (args.Length == 2 ? " " + args[1] : "");
            start.EnvironmentVariables["PATH"] = runtime + ";" + Environment.SystemDirectory;
            using (Process child = Process.Start(start))
            {
                if (child == null) return Reject();
                child.WaitForExit();
                return child.ExitCode;
            }
        }
        catch (Exception)
        {
            return Reject();
        }
    }

    private static string CheckedFile(string path)
    {
        if (!Path.IsPathRooted(path) || path.IndexOf('"') >= 0)
            throw new IOException("Invalid installation path");
        if ((File.GetAttributes(path) & (FileAttributes.ReparsePoint | FileAttributes.Directory)) != 0)
            throw new IOException("Invalid installation file");
        for (DirectoryInfo dir = new FileInfo(path).Directory; dir != null; dir = dir.Parent)
        {
            if ((dir.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Invalid installation directory");
        }
        return path;
    }

    private static string Quote(string file)
    {
        // CheckedFile rejects embedded quotes; each argument ends in a filename.
        return "\"" + file + "\"";
    }

    private static int Reject()
    {
        Console.Error.WriteLine("{\"event\":\"launcher\",\"outcome\":\"startup_rejected\"}");
        return 1;
    }
}
