// Package resbuild builds Windows resources (icon group and version information) in memory.
// The launcher uses it to give its private copy of pythonw.exe the name, version and icon of Resona,
// so Task Manager shows "Resona" instead of "Python". Pure Go: the byte layout is unit-tested on any OS.
package resbuild

import (
	"encoding/binary"
	"errors"
	"unicode/utf16"
)

// Image is one entry of an .ico file.
type Image struct {
	W, H, ColorCount byte
	Planes, BitCount uint16
	Data             []byte
}

// ParseICO reads the images of an .ico file (PNG or BMP payloads are both copied unchanged).
func ParseICO(b []byte) ([]Image, error) {
	if len(b) < 6 || binary.LittleEndian.Uint16(b[2:]) != 1 {
		return nil, errors.New("not an .ico file")
	}
	n := int(binary.LittleEndian.Uint16(b[4:]))
	if n == 0 || len(b) < 6+16*n {
		return nil, errors.New("empty or truncated .ico file")
	}
	out := make([]Image, 0, n)
	for i := 0; i < n; i++ {
		e := b[6+16*i:]
		size := int(binary.LittleEndian.Uint32(e[8:]))
		off := int(binary.LittleEndian.Uint32(e[12:]))
		if off < 0 || size <= 0 || off+size > len(b) {
			return nil, errors.New("corrupt .ico entry")
		}
		out = append(out, Image{W: e[0], H: e[1], ColorCount: e[2], Planes: binary.LittleEndian.Uint16(e[4:]),
			BitCount: binary.LittleEndian.Uint16(e[6:]), Data: b[off : off+size]})
	}
	return out, nil
}

// GroupIcon builds the RT_GROUP_ICON payload; image i (1-based) is stored as RT_ICON id i.
func GroupIcon(imgs []Image) []byte {
	g := make([]byte, 6, 6+14*len(imgs))
	binary.LittleEndian.PutUint16(g[2:], 1)
	binary.LittleEndian.PutUint16(g[4:], uint16(len(imgs)))
	for i, im := range imgs {
		e := make([]byte, 14)
		e[0], e[1], e[2] = im.W, im.H, im.ColorCount
		binary.LittleEndian.PutUint16(e[4:], im.Planes)
		binary.LittleEndian.PutUint16(e[6:], im.BitCount)
		binary.LittleEndian.PutUint32(e[8:], uint32(len(im.Data)))
		binary.LittleEndian.PutUint16(e[12:], uint16(i+1))
		g = append(g, e...)
	}
	return g
}

func u16(s string) []byte {
	w := utf16.Encode([]rune(s))
	b := make([]byte, 2*len(w))
	for i, c := range w {
		binary.LittleEndian.PutUint16(b[2*i:], c)
	}
	return b
}

func pad4(b []byte) []byte {
	for len(b)%4 != 0 {
		b = append(b, 0)
	}
	return b
}

// block is one node of the VS_VERSIONINFO tree: length, value length, type, key, value, children.
func block(key string, value []byte, children [][]byte, wtype uint16, vlen int) []byte {
	if vlen < 0 {
		vlen = len(value)
	}
	body := make([]byte, 6)
	binary.LittleEndian.PutUint16(body[2:], uint16(vlen))
	binary.LittleEndian.PutUint16(body[4:], wtype)
	body = pad4(append(body, u16(key+"\x00")...))
	body = append(body, value...)
	if len(children) > 0 {
		body = pad4(body)
		for i, c := range children {
			body = append(body, c...)
			if i < len(children)-1 {
				body = pad4(body)
			}
		}
	}
	binary.LittleEndian.PutUint16(body[0:], uint16(len(body)))
	return body
}

// KV is one string of the version information (CompanyName, FileDescription, ...).
type KV struct{ Key, Value string }

// VersionInfo builds the RT_VERSION payload (language 0409, codepage 04B0).
func VersionInfo(ver [4]uint16, strs []KV) []byte {
	fixed := make([]byte, 52)
	vals := []uint32{0xFEEF04BD, 0x00010000, uint32(ver[0])<<16 | uint32(ver[1]), uint32(ver[2])<<16 | uint32(ver[3]),
		uint32(ver[0])<<16 | uint32(ver[1]), uint32(ver[2])<<16 | uint32(ver[3]), 0x3F, 0, 0x00040004, 1, 0, 0, 0}
	for i, v := range vals {
		binary.LittleEndian.PutUint32(fixed[4*i:], v)
	}
	var kids [][]byte
	for _, s := range strs {
		kids = append(kids, block(s.Key, append(u16(s.Value), 0, 0), nil, 1, len(utf16.Encode([]rune(s.Value)))+1))
	}
	table := block("040904B0", nil, kids, 1, 0)
	sfi := block("StringFileInfo", nil, [][]byte{table}, 1, 0)
	tr := make([]byte, 4)
	binary.LittleEndian.PutUint16(tr[0:], 0x409)
	binary.LittleEndian.PutUint16(tr[2:], 0x4B0)
	vfi := block("VarFileInfo", nil, [][]byte{block("Translation", tr, nil, 0, 4)}, 1, 0)
	return block("VS_VERSION_INFO", fixed, [][]byte{sfi, vfi}, 0, 52)
}
