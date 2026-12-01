//go:build windows

package main

// Installer logic: files, shortcuts, "Apps & features" entry, first-time setup, uninstall.
// Per-user install (no administrator rights): %LOCALAPPDATA%\Programs\Resona.

import (
	"embed"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

//go:embed payload/Resona.exe payload/icon.ico
var payload embed.FS

const (
	appName   = "Resona"
	author    = "aeliok"
	appVer    = "0.8.34R"
	uninstKey = `Software\Microsoft\Windows\CurrentVersion\Uninstall\Resona`
)

var (
	kernel32 = syscall.NewLazyDLL("kernel32.dll")
	user32   = syscall.NewLazyDLL("user32.dll")
	advapi32 = syscall.NewLazyDLL("advapi32.dll")
	shell32  = syscall.NewLazyDLL("shell32.dll")
	ole32    = syscall.NewLazyDLL("ole32.dll")

	procMessageBox    = user32.NewProc("MessageBoxW")
	procRegCreateKey  = advapi32.NewProc("RegCreateKeyExW")
	procRegSetValue   = advapi32.NewProc("RegSetValueExW")
	procRegCloseKey   = advapi32.NewProc("RegCloseKey")
	procRegDeleteTree = advapi32.NewProc("RegDeleteTreeW")
	procKnownFolder   = shell32.NewProc("SHGetKnownFolderPath")
	procCoTaskMemFree = ole32.NewProc("CoTaskMemFree")
	procChangeNotify  = shell32.NewProc("SHChangeNotify")
)

type options struct {
	desktop bool // desktop shortcut
	launch  bool // start Resona at the end
}

func utf16p(s string) *uint16 { p, _ := syscall.UTF16PtrFromString(s); return p }

func msgBox(text, title string, flags uintptr) int {
	r, _, _ := procMessageBox.Call(0, uintptr(unsafe.Pointer(utf16p(text))), uintptr(unsafe.Pointer(utf16p(title))), flags)
	return int(r)
}

func exists(p string) bool { _, err := os.Stat(p); return err == nil }

func localAppData() string {
	if v := os.Getenv("LOCALAPPDATA"); v != "" {
		return v
	}
	h, _ := os.UserHomeDir()
	return filepath.Join(h, "AppData", "Local")
}

func installDir() string { return filepath.Join(localAppData(), "Programs", appName) }
func dataDir() string    { return filepath.Join(localAppData(), appName) }

// Known folders (they can be redirected, e.g. OneDrive Desktop).
func knownFolder(guid syscall.GUID, fallback string) string {
	var p *uint16
	hr, _, _ := procKnownFolder.Call(uintptr(unsafe.Pointer(&guid)), 0, 0, uintptr(unsafe.Pointer(&p)))
	if hr != 0 || p == nil {
		return fallback
	}
	defer procCoTaskMemFree.Call(uintptr(unsafe.Pointer(p)))
	n := 0
	for ptr := unsafe.Pointer(p); *(*uint16)(ptr) != 0; ptr = unsafe.Add(ptr, 2) {
		n++
	}
	return string(utf16.Decode(unsafe.Slice(p, n)))
}

var (
	guidDesktop  = syscall.GUID{Data1: 0xB4BFCC3A, Data2: 0xDB2C, Data3: 0x424C, Data4: [8]byte{0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41}}
	guidPrograms = syscall.GUID{Data1: 0xA77F5D77, Data2: 0x2E2B, Data3: 0x44C3, Data4: [8]byte{0xA6, 0xA2, 0xAB, 0xA6, 0x01, 0x05, 0x4A, 0x51}}
)

func desktopLnk() string {
	return filepath.Join(knownFolder(guidDesktop, filepath.Join(os.Getenv("USERPROFILE"), "Desktop")), appName+".lnk")
}
func startMenuLnk() string {
	return filepath.Join(knownFolder(guidPrograms, filepath.Join(os.Getenv("APPDATA"), "Microsoft", "Windows", "Start Menu", "Programs")), appName+".lnk")
}

// Runs a helper without a window.
func quiet(name string, args ...string) (string, error) {
	cmd := exec.Command(name, args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000} // CREATE_NO_WINDOW
	b, err := cmd.CombinedOutput()
	return string(b), err
}

func sys32(exe string) string { return filepath.Join(os.Getenv("SystemRoot"), "System32", exe) }

// Closes a running Resona (the files cannot be replaced or deleted while it runs).
func killResona() {
	quiet(sys32("taskkill.exe"), "/F", "/T", "/IM", appName+".exe")
}

func resonaRunning() bool {
	o, err := quiet(sys32("tasklist.exe"), "/FI", "IMAGENAME eq "+appName+".exe", "/NH")
	return err == nil && strings.Contains(strings.ToLower(o), strings.ToLower(appName)+".exe")
}

// ───────────────────────────── shortcuts ─────────────────────────────

func psQuote(s string) string { return "'" + strings.ReplaceAll(s, "'", "''") + "'" }

func makeShortcut(lnk, target, workdir string) error {
	os.MkdirAll(filepath.Dir(lnk), 0o755)
	ps := fmt.Sprintf("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);$s.TargetPath=%s;$s.WorkingDirectory=%s;$s.IconLocation=%s;$s.Description='Resona - made by aeliok';$s.Save()",
		psQuote(lnk), psQuote(target), psQuote(workdir), psQuote(target+",0"))
	_, err := quiet(filepath.Join(os.Getenv("SystemRoot"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
		"-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps)
	if err == nil && exists(lnk) {
		return nil
	}
	// fallback: Windows Script Host (the script file is UTF-16 with a BOM, so any path works)
	q := func(s string) string { return `"` + strings.ReplaceAll(s, `"`, `""`) + `"` }
	vbs := "Set s = CreateObject(\"WScript.Shell\").CreateShortcut(" + q(lnk) + ")\r\ns.TargetPath = " + q(target) +
		"\r\ns.WorkingDirectory = " + q(workdir) + "\r\ns.IconLocation = " + q(target+",0") + "\r\ns.Description = \"Resona - made by aeliok\"\r\ns.Save\r\n"
	w := utf16.Encode([]rune(vbs))
	buf := []byte{0xFF, 0xFE}
	for _, c := range w {
		buf = append(buf, byte(c), byte(c>>8))
	}
	tmp := filepath.Join(os.TempDir(), "resona-lnk.vbs")
	if err := os.WriteFile(tmp, buf, 0o644); err != nil {
		return err
	}
	defer os.Remove(tmp)
	if _, err := quiet(sys32("wscript.exe"), "//B", "//Nologo", tmp); err != nil {
		return err
	}
	if !exists(lnk) {
		return errors.New("the shortcut was not created")
	}
	return nil
}

// Windows keeps a cache of icons: after an update the old picture of Resona could stay on the shortcuts.
func refreshIcons() {
	procChangeNotify.Call(0x08000000, 0, 0, 0) // SHCNE_ASSOCCHANGED: every icon is read again
	quiet(sys32("ie4uinit.exe"), "-show")      // Windows 10 / 11: empties the icon cache
}

// ───────────────────────────── registry ─────────────────────────────

func regSet(hkey uintptr, name string, typ uint32, data []byte) {
	var p *byte
	if len(data) > 0 {
		p = &data[0]
	}
	procRegSetValue.Call(hkey, uintptr(unsafe.Pointer(utf16p(name))), 0, uintptr(typ), uintptr(unsafe.Pointer(p)), uintptr(len(data)))
}

func regStr(hkey uintptr, name, v string) {
	w := utf16.Encode([]rune(v + "\x00"))
	b := make([]byte, 2*len(w))
	for i, c := range w {
		b[2*i], b[2*i+1] = byte(c), byte(c>>8)
	}
	regSet(hkey, name, 1, b) // REG_SZ
}

func regDword(hkey uintptr, name string, v uint32) {
	regSet(hkey, name, 4, []byte{byte(v), byte(v >> 8), byte(v >> 16), byte(v >> 24)}) // REG_DWORD
}

const hkcu = 0x80000001

func registerUninstall(dir string) {
	var h uintptr
	r, _, _ := procRegCreateKey.Call(hkcu, uintptr(unsafe.Pointer(utf16p(uninstKey))), 0, 0, 0, 0x20006, 0, uintptr(unsafe.Pointer(&h)), 0)
	if r != 0 || h == 0 {
		return
	}
	defer procRegCloseKey.Call(h)
	regStr(h, "DisplayName", appName)
	regStr(h, "DisplayVersion", appVer)
	regStr(h, "Publisher", author)
	regStr(h, "DisplayIcon", filepath.Join(dir, appName+".exe"))
	regStr(h, "InstallLocation", dir)
	regStr(h, "UninstallString", `"`+filepath.Join(dir, "Uninstall.exe")+`" /uninstall`)
	regStr(h, "QuietUninstallString", `"`+filepath.Join(dir, "Uninstall.exe")+`" /uninstall /s`)
	regDword(h, "NoModify", 1)
	regDword(h, "NoRepair", 1)
	regDword(h, "EstimatedSize", 20000)
}

func unregisterUninstall() {
	procRegDeleteTree.Call(hkcu, uintptr(unsafe.Pointer(utf16p(uninstKey))))
}

// ───────────────────────────── install ─────────────────────────────

// status is called with a short text and a progress value 0..1 (negative = unknown duration).
type status func(text string, p float64)

func copySelf(dst string) error {
	self, err := os.Executable()
	if err != nil {
		return err
	}
	b, err := os.ReadFile(self)
	if err != nil {
		return err
	}
	os.Remove(dst)
	return os.WriteFile(dst, b, 0o755)
}

func doInstall(o options, st status) (warn string, err error) {
	dir := installDir()
	st("Closing Resona if it is running…", 0.03)
	killResona()
	st("Copying files…", 0.08)
	if err = os.MkdirAll(dir, 0o755); err != nil {
		return "", fmt.Errorf("cannot create %s: %w", dir, err)
	}
	exe := filepath.Join(dir, appName+".exe")
	for _, f := range []struct{ src, dst string }{{"payload/Resona.exe", exe}, {"payload/icon.ico", filepath.Join(dir, "icon.ico")}} {
		b, e := payload.ReadFile(f.src)
		if e != nil {
			return "", e
		}
		os.Remove(f.dst)
		if e := os.WriteFile(f.dst, b, 0o755); e != nil {
			return "", fmt.Errorf("cannot write %s: %w", f.dst, e)
		}
	}
	if e := copySelf(filepath.Join(dir, "Uninstall.exe")); e != nil {
		warn += "The uninstaller could not be created. "
	}
	st("Creating shortcuts…", 0.16)
	if e := makeShortcut(startMenuLnk(), exe, dir); e != nil {
		warn += "The Start menu shortcut could not be created. "
	}
	if o.desktop {
		if e := makeShortcut(desktopLnk(), exe, dir); e != nil {
			warn += "The desktop shortcut could not be created. "
		}
	}
	registerUninstall(dir)
	refreshIcons()
	st("Setting up Python, FFmpeg and libraries — a console window shows the progress…", -1)
	cmd := exec.Command(exe, "--setup")
	cmd.Dir = dir
	if e := cmd.Run(); e != nil {
		warn += "The component download did not finish: Resona will retry the next time it starts. "
	}
	st("Done", 1)
	return strings.TrimSpace(warn), nil
}

func startResona() {
	exe := filepath.Join(installDir(), appName+".exe")
	cmd := exec.Command(exe)
	cmd.Dir = installDir()
	cmd.Start()
}

// ───────────────────────────── uninstall ─────────────────────────────

func doUninstall(silent bool) {
	title := appName + " — Uninstall"
	if !silent && msgBox("Remove Resona from this PC?\n\nYour music files are never touched.", title, 0x24) != 6 { // MB_YESNO|MB_ICONQUESTION
		return
	}
	removeData := silent
	if !silent {
		removeData = msgBox("Also delete Resona's own data?\n\n"+dataDir()+"\n\n(the private Python, FFmpeg, Deno, settings, favourites and the cover cache — not your music)", title, 0x24) == 6
	}
	killResona()
	os.Remove(startMenuLnk())
	os.Remove(desktopLnk())
	unregisterUninstall()
	if removeData {
		os.RemoveAll(dataDir())
	}
	dir := installDir()
	// the running Uninstall.exe cannot delete itself: a small helper removes the folder right after we exit
	cmd := exec.Command(sys32("cmd.exe"), "/C", "ping -n 3 127.0.0.1 >nul & rmdir /s /q \""+dir+"\"")
	cmd.Dir = os.TempDir()                                                              // the helper must not run inside the folder it deletes
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000} // CREATE_NO_WINDOW
	cmd.Start()
	if !silent {
		msgBox("Resona has been removed.", title, 0x40)
	}
}
