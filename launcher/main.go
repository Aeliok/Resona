//go:build windows

// Resona — launcher and auto-installer.
// Made by aeliok · © aeliok, all rights reserved.
//
// What it does, in order, on every start (steps that are already done are skipped):
//  1. unpacks the Python files (app.py, rs_*.py, sv_*.py), ui.html, mini.html, icons and requirements.txt into %LOCALAPPDATA%\Resona
//  2. a private Python 3.12 in %LOCALAPPDATA%\Resona\python (the one on your PC is never touched)
//  3. Microsoft WebView2 (only if missing)
//  4. FFmpeg and Deno in %LOCALAPPDATA%\Resona\bin
//  5. the Python libraries from requirements.txt
//  6. python\Resona.exe: a copy of pythonw.exe with Resona's name, icon and version information,
//     so Task Manager shows "Resona" (and not "Python")
//  7. starts the app without a console window
//
// Build (Go >= 1.21, also from Linux/macOS):
//
//	python3 make_syso.py --ico ../icon.ico
//	mkdir -p payload && cp ../*.py ../ui.html ../mini.html ../requirements.txt ../icon.ico ../icon.png payload/
//	GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags "-H=windowsgui -s -w" -o ../Resona.exe .
//
// Options: Resona.exe --setup    installs/updates everything and exits (used by the installer)
//
//	Resona.exe --repair   reinstalls Python, libraries, FFmpeg and Deno
package main

import (
	"archive/zip"
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

//go:embed payload/*.py payload/ui.html payload/mini.html payload/requirements.txt payload/icon.ico payload/icon.png
var payload embed.FS

const (
	appName    = "Resona"
	legacyName = "MusicGrab" // name of the first version: its settings and FFmpeg/Deno are picked up
	author     = "aeliok"
	appVer     = "0.8.35R"
	fileVer    = "0.8.35.0"
	pyVer      = "3.12.10"
	wv2URL     = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
	denoURL    = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"

	mbError = 0x10 // MB_OK | MB_ICONERROR
	mbInfo  = 0x40 // MB_OK | MB_ICONINFORMATION
)

var versionNumbers = [4]uint16{0, 8, 14, 0}

var (
	pyURL      = "https://www.python.org/ftp/python/" + pyVer + "/python-" + pyVer + "-amd64.exe"
	ffmpegURLs = []string{
		"https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
		"https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
	}

	kernel32         = syscall.NewLazyDLL("kernel32.dll")
	user32           = syscall.NewLazyDLL("user32.dll")
	procAllocConsole = kernel32.NewProc("AllocConsole")
	procFreeConsole  = kernel32.NewProc("FreeConsole")
	procSetOutputCP  = kernel32.NewProc("SetConsoleOutputCP")
	procSetTitle     = kernel32.NewProc("SetConsoleTitleW")
	procMessageBox   = user32.NewProc("MessageBoxW")

	logFile *os.File
	out     io.Writer = io.Discard
	console *os.File
)

// ───────────────────────────── interface ─────────────────────────────

func msgBox(text string, flags uintptr) {
	t, _ := syscall.UTF16PtrFromString(text)
	c, _ := syscall.UTF16PtrFromString(appName + " — by " + author)
	procMessageBox.Call(0, uintptr(unsafe.Pointer(t)), uintptr(unsafe.Pointer(c)), flags)
}

func logf(format string, a ...any) {
	s := fmt.Sprintf(format, a...)
	fmt.Fprintln(out, s)
	if logFile != nil {
		fmt.Fprintf(logFile, "%s  %s\n", time.Now().Format("2006-01-02 15:04:05"), strings.TrimLeft(s, "\n"))
	}
}

// The console window only appears when there is really something to install.
func openConsole() {
	if console != nil {
		return
	}
	procAllocConsole.Call()
	procSetOutputCP.Call(65001)
	t, _ := syscall.UTF16PtrFromString(appName + " — first-time setup")
	procSetTitle.Call(uintptr(unsafe.Pointer(t)))
	if f, err := os.OpenFile("CONOUT$", os.O_RDWR, 0); err == nil {
		console, out = f, f
	}
	logf("\n  %s %s — made by %s\n  First-time setup: downloading and installing everything Resona needs (one time only).\n  Please don't close this window, it closes by itself.", appName, appVer, author)
}

func closeConsole() {
	if console == nil {
		return
	}
	out = io.Discard
	console.Close()
	console = nil
	procFreeConsole.Call()
}

type progress struct {
	total, n int64
	last     int
	w        io.Writer
}

func (p *progress) Write(b []byte) (int, error) {
	p.n += int64(len(b))
	cur := int(p.n >> 20)
	if p.total > 0 {
		cur = int(p.n * 100 / p.total)
	}
	if cur != p.last {
		p.last = cur
		if p.total > 0 {
			fmt.Fprintf(p.w, "\r    %3d%%   %d / %d MB   ", cur, p.n>>20, p.total>>20)
		} else {
			fmt.Fprintf(p.w, "\r    %d MB   ", cur)
		}
	}
	return len(b), nil
}

// ───────────────────────────── utilities ─────────────────────────────

func dataDir() string {
	if v := os.Getenv("LOCALAPPDATA"); v != "" {
		return filepath.Join(v, appName)
	}
	h, _ := os.UserHomeDir()
	return filepath.Join(h, "AppData", "Local", appName)
}

func exists(p string) bool { _, err := os.Stat(p); return err == nil }

// First start after the switch from MusicGrab to Resona: brings settings, favourites and the tools
// already downloaded (FFmpeg, Deno). The old folder is left untouched.
func migrateLegacy(dir string) {
	if exists(filepath.Join(dir, "settings.json")) || exists(filepath.Join(dir, "bin", "ffmpeg.exe")) {
		return
	}
	old := filepath.Join(filepath.Dir(dir), legacyName)
	if !exists(old) {
		return
	}
	if b, err := os.ReadFile(filepath.Join(old, "settings.json")); err == nil {
		if os.WriteFile(filepath.Join(dir, "settings.json"), b, 0o644) == nil {
			logf("Recovered the settings from %s", old)
		}
	}
	oldBin := filepath.Join(old, "bin")
	if exists(filepath.Join(oldBin, "ffmpeg.exe")) {
		newBin := filepath.Join(dir, "bin")
		os.Remove(newBin) // empty: only to make room for the rename
		if err := os.Rename(oldBin, newBin); err != nil {
			os.MkdirAll(newBin, 0o755) // never mind: they are downloaded again
		} else {
			logf("Moved FFmpeg and Deno from %s", old)
		}
	}
}

func depsMarker(dir string) string { return filepath.Join(dir, ".deps") }

func hasArg(a string) bool {
	for _, x := range os.Args[1:] {
		if strings.EqualFold(x, a) {
			return true
		}
	}
	return false
}

func okExit(err error, codes ...int) error {
	var ee *exec.ExitError
	if errors.As(err, &ee) {
		for _, c := range codes {
			if ee.ExitCode() == c {
				return nil
			}
		}
	}
	return err
}

// Runs a program showing its output in the setup console.
func run(name string, args ...string) error {
	logf("> %s %s", filepath.Base(name), strings.Join(args, " "))
	cmd := exec.Command(name, args...)
	cmd.Stdout, cmd.Stderr = out, out
	return cmd.Run()
}

// Runs a helper program without showing any window.
func quiet(name string, args ...string) (string, error) {
	cmd := exec.Command(name, args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000} // CREATE_NO_WINDOW
	b, err := cmd.CombinedOutput()
	return string(b), err
}

func download(url, dest string) error {
	logf("Downloading %s", url)
	req, err := http.NewRequest("GET", url, nil)
	if err != nil {
		return err
	}
	req.Header.Set("User-Agent", "Resona-Launcher/"+appVer+" (by aeliok)")
	client := &http.Client{Transport: &http.Transport{
		Proxy:                 http.ProxyFromEnvironment,
		TLSHandshakeTimeout:   20 * time.Second,
		ResponseHeaderTimeout: 60 * time.Second,
	}}
	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("HTTP %d from %s", resp.StatusCode, url)
	}
	tmp := dest + ".part"
	f, err := os.Create(tmp)
	if err != nil {
		return err
	}
	_, err = io.Copy(f, io.TeeReader(resp.Body, &progress{total: resp.ContentLength, last: -1, w: out}))
	f.Close()
	fmt.Fprintln(out)
	if err != nil {
		os.Remove(tmp)
		return err
	}
	return os.Rename(tmp, dest)
}

func writeZipFile(f *zip.File, dest string) error {
	rc, err := f.Open()
	if err != nil {
		return err
	}
	defer rc.Close()
	tmp := dest + ".part"
	w, err := os.Create(tmp)
	if err != nil {
		return err
	}
	_, err = io.Copy(w, rc)
	w.Close()
	if err != nil {
		os.Remove(tmp)
		return err
	}
	return os.Rename(tmp, dest)
}

// want: final path inside the zip (e.g. "bin/ffmpeg.exe", lower case) -> destination file.
func extractFromZip(zipPath string, want map[string]string) error {
	zr, err := zip.OpenReader(zipPath)
	if err != nil {
		return err
	}
	defer zr.Close()
	found := map[string]bool{}
	for _, f := range zr.File {
		name := strings.ToLower(strings.ReplaceAll(f.Name, "\\", "/"))
		for suffix, dest := range want {
			if name == suffix || strings.HasSuffix(name, "/"+suffix) {
				if err := writeZipFile(f, dest); err != nil {
					return err
				}
				found[suffix] = true
			}
		}
	}
	for suffix := range want {
		if !found[suffix] {
			return fmt.Errorf("%s not found in the archive", suffix)
		}
	}
	return nil
}

func tmpDir(dir string) string {
	t := filepath.Join(dir, "tmp")
	os.MkdirAll(t, 0o755)
	return t
}

func tailFile(path string, n int64) string {
	f, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer f.Close()
	if st, err := f.Stat(); err == nil && st.Size() > n {
		f.Seek(-n, io.SeekEnd)
	}
	b, _ := io.ReadAll(f)
	return strings.TrimSpace(string(b))
}

// ───────────────────────────── setup steps ─────────────────────────────

func pyDir(dir string) string   { return filepath.Join(dir, "python") }
func pyExe(dir string) string   { return filepath.Join(pyDir(dir), "python.exe") }
func pywExe(dir string) string  { return filepath.Join(pyDir(dir), "pythonw.exe") }
func pyPresent(dir string) bool { return exists(pyExe(dir)) && exists(pywExe(dir)) }

// Python 3.10-3.12 with ssl and pip: what the libraries need.
func pyUsable(p string) bool {
	if !exists(p) {
		return false
	}
	o, err := quiet(p, "-c", "import sys, ssl, ensurepip; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 12) else 1)")
	if err != nil {
		logf("Python not usable: %s\n  %v\n  %s", p, err, strings.TrimSpace(o))
	}
	return err == nil
}

// Pythons already on the PC (standard folders and the Windows registry): only used as a fallback
// when the official installer cannot create the private copy.
func pyCandidates() []string {
	var cands []string
	local, pf := os.Getenv("LOCALAPPDATA"), os.Getenv("ProgramFiles")
	for _, v := range []string{"312", "311", "310"} {
		cands = append(cands,
			filepath.Join(local, "Programs", "Python", "Python"+v, "python.exe"),
			filepath.Join(pf, "Python"+v, "python.exe"))
	}
	reg := filepath.Join(os.Getenv("SystemRoot"), "System32", "reg.exe")
	for _, hive := range []string{"HKCU", "HKLM"} {
		for _, v := range []string{"3.12", "3.11", "3.10"} {
			o, err := quiet(reg, "query", hive+`\Software\Python\PythonCore\`+v+`\InstallPath`, "/ve")
			if err != nil {
				continue
			}
			for _, ln := range strings.Split(o, "\n") {
				if i := strings.Index(ln, "REG_SZ"); i >= 0 {
					if p := strings.TrimSpace(ln[i+len("REG_SZ"):]); p != "" {
						cands = append(cands, filepath.Join(p, "python.exe"))
					}
				}
			}
		}
	}
	return cands
}

func installPython(dir string) error {
	exe := filepath.Join(tmpDir(dir), "python-installer.exe")
	if err := download(pyURL, exe); err != nil {
		return err
	}
	defer os.Remove(exe)
	setupLog := filepath.Join(tmpDir(dir), "python-setup.log")
	logf("Installing Python %s (only for Resona: your PATH and your own Python are not touched)...", pyVer)
	err := okExit(run(exe, "/quiet", "/log", setupLog, "InstallAllUsers=0", "PrependPath=0", "Include_launcher=0",
		"Include_test=0", "Include_doc=0", "Include_tcltk=0", "Include_pip=1", "Shortcuts=0", "AssociateFiles=0",
		"TargetDir="+pyDir(dir)), 3010)
	logf("The Python installer finished: %v", err)
	return err
}

// Copies an existing Python (without its site-packages) to Resona's private folder.
func copyPython(src, dst string) error {
	skip := map[string]bool{"site-packages": true, "test": true, "__pycache__": true, "doc": true, "scripts": true, "tcl": true, "tools": true}
	return filepath.WalkDir(src, func(p string, d os.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		rel, _ := filepath.Rel(src, p)
		if rel == "." {
			return os.MkdirAll(dst, 0o755)
		}
		if d.IsDir() {
			if skip[strings.ToLower(d.Name())] {
				return filepath.SkipDir
			}
			return os.MkdirAll(filepath.Join(dst, rel), 0o755)
		}
		return copyFile(p, filepath.Join(dst, rel))
	})
}

func makePython(dir string) error {
	os.RemoveAll(pyDir(dir)) // a half-installed copy is of no use
	instErr := installPython(dir)
	if exists(pyExe(dir)) {
		// right after the installation an antivirus can still keep python.exe locked: a few more tries
		for i := 0; i < 6; i++ {
			if pyUsable(pyExe(dir)) && exists(pywExe(dir)) {
				return nil
			}
			time.Sleep(3 * time.Second)
		}
	}
	// the installer did not create a usable copy (for example it only "modified" an existing Python 3.12.10):
	// copy a Python that is already on the PC
	seen := map[string]bool{}
	for _, c := range pyCandidates() {
		k := strings.ToLower(c)
		if seen[k] || !exists(c) {
			continue
		}
		seen[k] = true
		if m, _ := filepath.Glob(filepath.Join(filepath.Dir(c), "python3*.dll")); len(m) == 0 || !pyUsable(c) {
			continue
		}
		logf("Using a copy of the Python found in %s", filepath.Dir(c))
		os.RemoveAll(pyDir(dir))
		if err := copyPython(filepath.Dir(c), pyDir(dir)); err != nil {
			logf("Copy failed: %v", err)
			continue
		}
		if err := run(pyExe(dir), "-m", "ensurepip", "--upgrade", "--default-pip"); err != nil {
			logf("ensurepip failed: %v", err)
			continue
		}
		if pyUsable(pyExe(dir)) && exists(pywExe(dir)) {
			return nil
		}
	}
	return fmt.Errorf("Python could not be set up (%v).\nThe reason is written in %s\n(the Python installer's own log is in %s)", instErr,
		filepath.Join(dir, "install.log"), filepath.Join(dir, "tmp", "python-setup.log"))
}

func webview2Installed() bool {
	const id = `{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`
	reg := filepath.Join(os.Getenv("SystemRoot"), "System32", "reg.exe")
	for _, k := range []string{
		`HKLM\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\` + id,
		`HKLM\SOFTWARE\Microsoft\EdgeUpdate\Clients\` + id,
		`HKCU\Software\Microsoft\EdgeUpdate\Clients\` + id,
	} {
		o, err := quiet(reg, "query", k, "/v", "pv")
		if err == nil && strings.Contains(o, "REG_SZ") && !strings.Contains(o, "0.0.0.0") {
			return true
		}
	}
	return false
}

func installWebView2(dir string) error {
	exe := filepath.Join(tmpDir(dir), "MicrosoftEdgeWebview2Setup.exe")
	if err := download(wv2URL, exe); err != nil {
		return err
	}
	defer os.Remove(exe)
	logf("Installing WebView2 (Windows may ask for confirmation)...")
	return okExit(run(exe, "/silent", "/install"), 3010)
}

func installFFmpeg(dir string) error {
	bin := filepath.Join(dir, "bin")
	var last error
	for _, u := range ffmpegURLs {
		zp := filepath.Join(tmpDir(dir), "ffmpeg.zip")
		if err := download(u, zp); err != nil {
			last = err
			continue
		}
		err := extractFromZip(zp, map[string]string{
			"bin/ffmpeg.exe":  filepath.Join(bin, "ffmpeg.exe"),
			"bin/ffprobe.exe": filepath.Join(bin, "ffprobe.exe"),
		})
		os.Remove(zp)
		if err == nil {
			return nil
		}
		last = err
	}
	return last
}

func installDeno(dir string) error {
	zp := filepath.Join(tmpDir(dir), "deno.zip")
	if err := download(denoURL, zp); err != nil {
		return err
	}
	defer os.Remove(zp)
	return extractFromZip(zp, map[string]string{"deno.exe": filepath.Join(dir, "bin", "deno.exe")})
}

func installDeps(dir, stamp string) error {
	err := run(pyExe(dir), "-m", "pip", "install", "--upgrade", "--disable-pip-version-check",
		"--no-warn-script-location", "-r", filepath.Join(dir, "requirements.txt"))
	if err != nil {
		return err
	}
	return os.WriteFile(depsMarker(dir), []byte(stamp), 0o644)
}

type step struct {
	title string
	ok    func() bool
	run   func() error
}

func setup(dir string) error {
	bin := filepath.Join(dir, "bin")
	req, _ := payload.ReadFile("payload/requirements.txt")
	sum := sha256.Sum256(append(req, []byte("|py"+pyVer)...))
	stamp := hex.EncodeToString(sum[:])

	steps := []step{
		{"Python " + pyVer + " (private copy for Resona)", func() bool { return pyPresent(dir) }, func() error { return makePython(dir) }},
		{"Microsoft WebView2 (graphics components)", webview2Installed, func() error { return installWebView2(dir) }},
		{"FFmpeg (audio conversion and cover art)", func() bool {
			return exists(filepath.Join(bin, "ffmpeg.exe")) && exists(filepath.Join(bin, "ffprobe.exe"))
		}, func() error { return installFFmpeg(dir) }},
		{"Deno (needed by yt-dlp for YouTube)", func() bool { return exists(filepath.Join(bin, "deno.exe")) },
			func() error { return installDeno(dir) }},
		{"Libraries (yt-dlp, pywebview, mutagen, pillow, ytmusicapi)", func() bool {
			b, _ := os.ReadFile(depsMarker(dir))
			return pyPresent(dir) && string(b) == stamp
		}, func() error { return installDeps(dir, stamp) }},
	}
	var todo []step
	for _, s := range steps {
		if !s.ok() {
			todo = append(todo, s)
		}
	}
	if len(todo) > 0 {
		openConsole()
		for i, s := range todo {
			logf("\n[%d/%d] %s", i+1, len(todo), s.title)
			if err := s.run(); err != nil {
				return fmt.Errorf("%s: %w", s.title, err)
			}
		}
		logf("\nAll done!")
	}
	// the Resona-branded copy of pythonw.exe (silent; if it fails the plain pythonw.exe is used)
	if err := ensureBranded(dir); err != nil {
		logf("Branding skipped (Task Manager will show Python): %v", err)
	}
	if len(todo) > 0 && !hasArg("--setup") {
		logf("Starting Resona...")
		time.Sleep(1200 * time.Millisecond)
	}
	return nil
}

func extractPayload(dir string) error {
	entries, err := payload.ReadDir("payload")
	if err != nil {
		return err
	}
	for _, e := range entries {
		data, err := payload.ReadFile("payload/" + e.Name())
		if err != nil {
			return err
		}
		if err := os.WriteFile(filepath.Join(dir, e.Name()), data, 0o644); err != nil {
			return err
		}
	}
	_ = os.Remove(filepath.Join(dir, "services.py")) // before 0.8.30R the accounts lived in one file; its pieces are sv_*.py now
	return nil
}

func launch(dir string) error {
	exe := brandedExe(dir)
	if !exists(exe) {
		exe = pywExe(dir)
	}
	if !exists(exe) {
		return errors.New("pythonw.exe not found in Resona's private Python")
	}
	logPath := filepath.Join(dir, "app.log")
	lf, err := os.Create(logPath)
	if err != nil {
		return err
	}
	cmd := exec.Command(exe, filepath.Join(dir, "app.py"))
	cmd.Dir = dir
	cmd.Env = append(os.Environ(), "RESONA_HOME="+dir, "PYTHONUTF8=1", "PYTHONNOUSERSITE=1",
		"PATH="+filepath.Join(dir, "bin")+";"+os.Getenv("PATH"))
	cmd.Stdout, cmd.Stderr = lf, lf
	if err := cmd.Start(); err != nil {
		return err
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	select {
	case err := <-done: // it closed right away with an error: show what happened
		if err != nil {
			msg := tailFile(logPath, 900)
			if msg == "" {
				msg = err.Error()
			}
			return fmt.Errorf("Resona closed immediately:\n%s", msg)
		}
	case <-time.After(8 * time.Second): // it is running: the launcher can leave
	}
	return nil
}

func fail(dir string, err error) {
	logf("ERROR: %v", err)
	msgBox(fmt.Sprintf("Something went wrong:\n\n%v\n\nDetails: %s\n\nCheck your internet connection and open Resona again to retry.",
		err, filepath.Join(dir, "install.log")), mbError)
	os.Exit(1)
}

func main() {
	dir := dataDir()
	if err := os.MkdirAll(filepath.Join(dir, "bin"), 0o755); err != nil {
		msgBox("Cannot create the folder "+dir+":\n"+err.Error(), mbError)
		os.Exit(1)
	}
	os.Setenv("PYTHONNOUSERSITE", "1") // libraries only from Resona's own Python
	logFile, _ = os.OpenFile(filepath.Join(dir, "install.log"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	logf("--- %s %s ---", appName, appVer)
	migrateLegacy(dir)
	if hasArg("--repair") {
		os.Remove(depsMarker(dir))
		os.Remove(brandMarker(dir))
		os.RemoveAll(pyDir(dir))
		os.RemoveAll(filepath.Join(dir, "bin"))
		os.MkdirAll(filepath.Join(dir, "bin"), 0o755)
	}
	if err := extractPayload(dir); err != nil {
		fail(dir, err)
	}
	if err := setup(dir); err != nil {
		fail(dir, err)
	}
	closeConsole()
	if hasArg("--setup") {
		return
	}
	// the old virtual environment (versions before 0.4R) is no longer used
	go os.RemoveAll(filepath.Join(dir, "venv"))
	if err := launch(dir); err != nil {
		fail(dir, err)
	}
}
