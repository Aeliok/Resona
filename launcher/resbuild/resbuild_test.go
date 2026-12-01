package resbuild

import (
	"crypto/sha256"
	"encoding/hex"
	"os"
	"testing"
)

// The expected hashes come from make_syso.py (the Python reference implementation, whose output was verified
// on the PE files); the Go code must produce exactly the same bytes.
func TestVersionInfoMatchesReference(t *testing.T) {
	v := VersionInfo([4]uint16{0, 4, 0, 0}, []KV{{"CompanyName", "aeliok"}, {"FileDescription", "Resona"}, {"FileVersion", "0.4.0.0"},
		{"InternalName", "Resona"}, {"LegalCopyright", "© aeliok — all rights reserved"}, {"OriginalFilename", "Resona.exe"},
		{"ProductName", "Resona"}, {"ProductVersion", "0.4R"}})
	h := sha256.Sum256(v)
	if len(v) != 680 || hex.EncodeToString(h[:]) != "09116fade6c1acb71d96a1c8e23ee8eb716a2c48ecdc7bf815e16ffbd2454602" {
		t.Fatalf("version resource differs from the reference: len=%d sha=%x", len(v), h)
	}
}

func TestGroupIconMatchesReference(t *testing.T) {
	b, err := os.ReadFile(os.Getenv("ICO"))
	if err != nil {
		t.Skip("set ICO=path/to/icon.ico")
	}
	imgs, err := ParseICO(b)
	if err != nil || len(imgs) != 7 {
		t.Fatalf("ParseICO: %v (%d images)", err, len(imgs))
	}
	g := GroupIcon(imgs)
	h := sha256.Sum256(g)
	if len(g) != 104 || hex.EncodeToString(h[:]) != "b60203544a0fd734f41aecba37d8e6f105b8f586e47a975579b10573e5bd85bb" {
		t.Fatalf("group icon differs from the reference: len=%d sha=%x", len(g), h)
	}
}

func TestParseICORejectsGarbage(t *testing.T) {
	for _, b := range [][]byte{nil, {1, 2, 3}, {0, 0, 2, 0, 1, 0}, {0, 0, 1, 0, 1, 0, 0}, {0, 0, 1, 0, 1, 0, 16, 16, 0, 0, 1, 0, 32, 0, 255, 255, 0, 0, 0, 0, 0, 0}} {
		if _, err := ParseICO(b); err == nil {
			t.Fatalf("garbage accepted: %v", b)
		}
	}
}
