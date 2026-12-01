//go:build windows

// Resona-Setup — made by aeliok · © aeliok, all rights reserved.
//
//	Resona-Setup.exe              graphical installer
//	Resona-Setup.exe /S           silent install (add /nodesktop to skip the desktop shortcut, /launch to start Resona)
//	Uninstall.exe                 (the same program, installed next to Resona.exe) removes Resona
//	Uninstall.exe /uninstall /S   silent uninstall, also deletes Resona's own data
package main

import (
	"os"
	"path/filepath"
	"strings"
)

func hasFlag(names ...string) bool {
	for _, a := range os.Args[1:] {
		a = strings.ToLower(a)
		for _, n := range names {
			if a == n {
				return true
			}
		}
	}
	return false
}

func main() {
	self := strings.ToLower(filepath.Base(os.Args[0]))
	silent := hasFlag("/s", "-s", "--silent", "/silent")
	if hasFlag("/uninstall", "--uninstall") || strings.HasPrefix(self, "uninstall") {
		doUninstall(silent)
		return
	}
	if silent {
		o := options{desktop: !hasFlag("/nodesktop", "--nodesktop"), launch: hasFlag("/launch", "--launch")}
		_, err := doInstall(o, func(string, float64) {})
		if err != nil {
			os.Exit(1)
		}
		if o.launch {
			startResona()
		}
		return
	}
	os.Exit(runGUI())
}
