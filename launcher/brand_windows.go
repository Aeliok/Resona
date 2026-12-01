//go:build windows

package main

// Branding of the private Python: Resona.exe is a copy of pythonw.exe whose icon and version information
// say "Resona", so Task Manager (and the taskbar) show Resona instead of Python.

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"syscall"
	"unsafe"

	"resona-launcher/resbuild"
)

const (
	rtIcon      = 3
	rtGroupIcon = 14
	rtVersion   = 16
	langUS      = 0x0409

	loadAsDatafile = 0x00000002
)

var (
	procBeginUpdate   = kernel32.NewProc("BeginUpdateResourceW")
	procUpdateRes     = kernel32.NewProc("UpdateResourceW")
	procEndUpdate     = kernel32.NewProc("EndUpdateResourceW")
	procLoadLibraryEx = kernel32.NewProc("LoadLibraryExW")
	procFreeLibrary   = kernel32.NewProc("FreeLibrary")
	procEnumNames     = kernel32.NewProc("EnumResourceNamesW")
	procEnumLangs     = kernel32.NewProc("EnumResourceLanguagesW")
)

func versionStrings() []resbuild.KV {
	return []resbuild.KV{
		{Key: "CompanyName", Value: author},
		{Key: "FileDescription", Value: appName},
		{Key: "FileVersion", Value: fileVer},
		{Key: "InternalName", Value: appName},
		{Key: "LegalCopyright", Value: "© " + author + " — all rights reserved"},
		{Key: "OriginalFilename", Value: appName + ".exe"},
		{Key: "ProductName", Value: appName},
		{Key: "ProductVersion", Value: appVer},
	}
}

type resID struct {
	id   uintptr // MAKEINTRESOURCE id (when str is empty)
	str  string  // or a resource name
	lang uint16
}

// ptr returns the value to pass as lpName; keep the returned pointer alive until the call has returned.
func (r resID) ptr() (uintptr, *uint16) {
	if r.str == "" {
		return r.id, nil
	}
	p, _ := syscall.UTF16PtrFromString(r.str)
	return uintptr(unsafe.Pointer(p)), p
}

// existingResources lists the resources of a type (and their languages) in an executable.
func existingResources(path string, typ uintptr) ([]resID, error) {
	p, err := syscall.UTF16PtrFromString(path)
	if err != nil {
		return nil, err
	}
	h, _, e := procLoadLibraryEx.Call(uintptr(unsafe.Pointer(p)), 0, loadAsDatafile)
	if h == 0 {
		return nil, fmt.Errorf("LoadLibraryEx: %v", e)
	}
	defer procFreeLibrary.Call(h)
	var names []resID
	cbName := syscall.NewCallback(func(hm, t, name, lp uintptr) uintptr {
		if name>>16 == 0 { // integer id (IS_INTRESOURCE)
			names = append(names, resID{id: name})
		} else {
			names = append(names, resID{str: syscall.UTF16ToString((*[1 << 12]uint16)(unsafe.Pointer(name))[:])}) //nolint:govet
		}
		return 1
	})
	procEnumNames.Call(h, typ, cbName, 0)
	var out []resID
	for _, n := range names {
		n := n
		cbLang := syscall.NewCallback(func(hm, t, name, lang, lp uintptr) uintptr {
			r := n
			r.lang = uint16(lang)
			out = append(out, r)
			return 1
		})
		np, keep := n.ptr()
		procEnumLangs.Call(h, typ, np, cbLang, 0)
		runtime.KeepAlive(keep)
	}
	return out, nil
}

func updateRes(h, typ uintptr, name resID, lang uint16, data []byte) error {
	var p uintptr
	if len(data) > 0 {
		p = uintptr(unsafe.Pointer(&data[0]))
	}
	np, keep := name.ptr()
	r, _, e := procUpdateRes.Call(h, typ, np, uintptr(lang), p, uintptr(len(data)))
	runtime.KeepAlive(keep)
	runtime.KeepAlive(data)
	if r == 0 {
		return fmt.Errorf("UpdateResource(type %d, name %v%d): %v", typ, name.str, name.id, e)
	}
	return nil
}

// rewriteResources replaces the icons and the version information of exe.
func rewriteResources(exe string, ico []byte) error {
	imgs, err := resbuild.ParseICO(ico)
	if err != nil {
		return err
	}
	var old [3][]resID
	for i, t := range []uintptr{rtIcon, rtGroupIcon, rtVersion} {
		if old[i], err = existingResources(exe, t); err != nil {
			return err
		}
	}
	p, err := syscall.UTF16PtrFromString(exe)
	if err != nil {
		return err
	}
	h, _, e := procBeginUpdate.Call(uintptr(unsafe.Pointer(p)), 0)
	if h == 0 {
		return fmt.Errorf("BeginUpdateResource: %v", e)
	}
	commit := false
	defer func() {
		if !commit {
			procEndUpdate.Call(h, 1) // discard
		}
	}()
	for i, t := range []uintptr{rtIcon, rtGroupIcon, rtVersion} { // remove what was there (any language)
		for _, r := range old[i] {
			if err := updateRes(h, t, r, r.lang, nil); err != nil {
				return err
			}
		}
	}
	for i, im := range imgs {
		if err := updateRes(h, rtIcon, resID{id: uintptr(i + 1)}, langUS, im.Data); err != nil {
			return err
		}
	}
	if err := updateRes(h, rtGroupIcon, resID{id: 1}, langUS, resbuild.GroupIcon(imgs)); err != nil {
		return err
	}
	if err := updateRes(h, rtVersion, resID{id: 1}, langUS, resbuild.VersionInfo(versionNumbers, versionStrings())); err != nil {
		return err
	}
	commit = true
	if r, _, e := procEndUpdate.Call(h, 0); r == 0 {
		return fmt.Errorf("EndUpdateResource: %v", e)
	}
	return nil
}

func copyFile(src, dst string) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	out, err := os.Create(dst)
	if err != nil {
		return err
	}
	if _, err := io.Copy(out, in); err != nil {
		out.Close()
		return err
	}
	return out.Close()
}

func brandMarker(dir string) string { return filepath.Join(dir, ".brand") }

// brandStamp identifies the result: it changes when the app version, the icon or the Python executable change.
func brandStamp(dir string) string {
	ico, _ := payload.ReadFile("payload/icon.ico")
	st, _ := os.Stat(filepath.Join(dir, "python", "pythonw.exe"))
	var size int64
	if st != nil {
		size = st.Size()
	}
	h := sha256.Sum256(append(ico, []byte(fmt.Sprintf("|%s|%d|v2", appVer, size))...))
	return hex.EncodeToString(h[:])
}

func brandedExe(dir string) string { return filepath.Join(dir, "python", appName+".exe") }

// ensureBranded makes python\Resona.exe. Any failure leaves the plain pythonw.exe in use (Task Manager then
// says "Python", but everything else works): the error is returned only to be logged.
func ensureBranded(dir string) error {
	src := filepath.Join(dir, "python", "pythonw.exe")
	dst := brandedExe(dir)
	if !exists(src) {
		return errors.New("pythonw.exe not found")
	}
	stamp := brandStamp(dir)
	if b, _ := os.ReadFile(brandMarker(dir)); string(b) == stamp && exists(dst) {
		return nil
	}
	ico, err := payload.ReadFile("payload/icon.ico")
	if err != nil {
		return err
	}
	tmp := dst + ".new"
	os.Remove(tmp)
	if err := copyFile(src, tmp); err != nil {
		return err
	}
	if err := rewriteResources(tmp, ico); err != nil {
		os.Remove(tmp)
		return err
	}
	// self-test: the modified executable must still start Python
	if o, err := quiet(tmp, "-c", "import sys; sys.exit(0)"); err != nil {
		os.Remove(tmp)
		return fmt.Errorf("the branded copy does not start (%v): %s", err, o)
	}
	os.Remove(dst)
	if err := os.Rename(tmp, dst); err != nil { // Resona.exe is running right now: keep the old one
		os.Remove(tmp)
		return err
	}
	return os.WriteFile(brandMarker(dir), []byte(stamp), 0o644)
}
