//go:build windows

package main

// Custom-painted installer window: pure black, no standard controls — everything is drawn
// with GDI into an off-screen bitmap (no flicker) and hit-tested by hand.

import (
	"path/filepath"
	"resona-setup/layout"
	"runtime"
	"sync"
	"syscall"
	"unicode/utf16"
	"unsafe"
)

const (
	wmDestroy     = 0x0002
	wmPaint       = 0x000F
	wmClose       = 0x0010
	wmEraseBkgnd  = 0x0014
	wmSetCursor   = 0x0020
	wmNcHitTest   = 0x0084
	wmKeyDown     = 0x0100
	wmTimer       = 0x0113
	wmMouseMove   = 0x0200
	wmLButtonDown = 0x0201
	wmLButtonUp   = 0x0202
	wmMouseLeave  = 0x02A3
	wmDpiChanged  = 0x02E0
	wmApp         = 0x8000
	wmDone        = wmApp + 1 // installation finished (worker → UI)
)

var (
	gdi32   = syscall.NewLazyDLL("gdi32.dll")
	msimg32 = syscall.NewLazyDLL("msimg32.dll")
	dwmapi  = syscall.NewLazyDLL("dwmapi.dll")

	pRegisterClassEx  = user32.NewProc("RegisterClassExW")
	pCreateWindowEx   = user32.NewProc("CreateWindowExW")
	pDefWindowProc    = user32.NewProc("DefWindowProcW")
	pGetMessage       = user32.NewProc("GetMessageW")
	pTranslateMessage = user32.NewProc("TranslateMessage")
	pDispatchMessage  = user32.NewProc("DispatchMessageW")
	pPostQuitMessage  = user32.NewProc("PostQuitMessage")
	pPostMessage      = user32.NewProc("PostMessageW")
	pShowWindow       = user32.NewProc("ShowWindow")
	pUpdateWindow     = user32.NewProc("UpdateWindow")
	pInvalidateRect   = user32.NewProc("InvalidateRect")
	pBeginPaint       = user32.NewProc("BeginPaint")
	pEndPaint         = user32.NewProc("EndPaint")
	pGetClientRect    = user32.NewProc("GetClientRect")
	pLoadCursor       = user32.NewProc("LoadCursorW")
	pSetCursor        = user32.NewProc("SetCursor")
	pLoadImage        = user32.NewProc("LoadImageW")
	pDrawIconEx       = user32.NewProc("DrawIconEx")
	pDestroyWindow    = user32.NewProc("DestroyWindow")
	pSetTimer         = user32.NewProc("SetTimer")
	pKillTimer        = user32.NewProc("KillTimer")
	pScreenToClient   = user32.NewProc("ScreenToClient")
	pTrackMouseEvent  = user32.NewProc("TrackMouseEvent")
	pGetSystemMetrics = user32.NewProc("GetSystemMetrics")
	pSetWindowPos     = user32.NewProc("SetWindowPos")
	pGetDpiForWindow  = user32.NewProc("GetDpiForWindow")
	pSetForeground    = user32.NewProc("SetForegroundWindow")
	pFillRect         = user32.NewProc("FillRect")
	pDrawText         = user32.NewProc("DrawTextW")
	pGetModuleHandle  = kernel32.NewProc("GetModuleHandleW")
	pCreateMutex      = kernel32.NewProc("CreateMutexW")
	pCreateCompatDC   = gdi32.NewProc("CreateCompatibleDC")
	pCreateCompatBmp  = gdi32.NewProc("CreateCompatibleBitmap")
	pSelectObject     = gdi32.NewProc("SelectObject")
	pDeleteObject     = gdi32.NewProc("DeleteObject")
	pDeleteDC         = gdi32.NewProc("DeleteDC")
	pBitBlt           = gdi32.NewProc("BitBlt")
	pCreateSolidBrush = gdi32.NewProc("CreateSolidBrush")
	pCreatePen        = gdi32.NewProc("CreatePen")
	pGetStockObject   = gdi32.NewProc("GetStockObject")
	pRoundRect        = gdi32.NewProc("RoundRect")
	pCreateFont       = gdi32.NewProc("CreateFontW")
	pSetBkMode        = gdi32.NewProc("SetBkMode")
	pSetTextColor     = gdi32.NewProc("SetTextColor")
	pTextOut          = gdi32.NewProc("TextOutW")
	pGetTextExtent    = gdi32.NewProc("GetTextExtentPoint32W")
	pPolyline         = gdi32.NewProc("Polyline")
	pGradientFill     = msimg32.NewProc("GradientFill")
	pDwmSetWindowAttr = dwmapi.NewProc("DwmSetWindowAttribute")
	pDwmExtendFrame   = dwmapi.NewProc("DwmExtendFrameIntoClientArea")
)

type rect struct{ l, t, r, b int32 }
type point struct{ x, y int32 }
type msgT struct {
	hwnd    uintptr
	message uint32
	wParam  uintptr
	lParam  uintptr
	time    uint32
	pt      point
}
type paintStruct struct {
	hdc      uintptr
	fErase   int32
	rcPaint  rect
	fRestore int32
	fIncUpd  int32
	reserved [32]byte
}
type wndClassEx struct {
	size       uint32
	style      uint32
	wndProc    uintptr
	clsExtra   int32
	wndExtra   int32
	instance   uintptr
	icon       uintptr
	cursor     uintptr
	background uintptr
	menuName   *uint16
	className  *uint16
	iconSm     uintptr
}
type trackMouse struct {
	size, flags uint32
	hwnd        uintptr
	hover       uint32
}
type triVertex struct {
	x, y                    int32
	red, green, blue, alpha uint16
}
type gradRect struct{ ul, lr uint32 }

// ───────────────────────────── palette (COLORREF = 0x00BBGGRR) ─────────────────────────────

func rgb(r, g, b uint8) uintptr { return uintptr(r) | uintptr(g)<<8 | uintptr(b)<<16 }

var (
	cBlack = rgb(0, 0, 0)
	cWhite = rgb(255, 255, 255)
	cDim   = rgb(140, 140, 156)
	cFaint = rgb(58, 58, 68)
	cLine  = rgb(44, 44, 54)
	cPanel = rgb(10, 10, 14)
	cRed   = rgb(251, 113, 133)
	cGrad  = [4][3]uint8{{139, 92, 246}, {34, 211, 238}, {244, 114, 182}, {251, 146, 60}} // violet, cyan, pink, orange
)

// ───────────────────────────── state ─────────────────────────────

const (
	pgWelcome = iota
	pgWorking
	pgDone
	pgFailed
)

const (
	idNone = iota
	idClose
	idPrimary
	idSecondary
	idDesktop
	idLaunch
)

type hit struct {
	id int
	r  rect
}

type ui struct {
	mu       sync.Mutex
	hwnd     uintptr
	inst     uintptr
	icon     uintptr
	dpi      int32
	page     int
	opts     options
	hover    int
	down     int
	tracking bool
	existing bool
	text     string  // status line while working
	target   float64 // progress reported by the worker (<0 = unknown)
	shown    float64 // eased value that is painted
	phase    float64 // animation clock
	warn     string
	errMsg   string
	fonts    map[string]uintptr
	fontDPI  int32
}

var app = &ui{hover: idNone, down: idNone, opts: options{desktop: true, launch: true}}

func (u *ui) s(v float64) int32 { return int32(v*float64(u.dpi)/96 + 0.5) }

// Window size in logical pixels.
const winW, winH = layout.WinW, layout.WinH

// ───────────────────────────── entry ─────────────────────────────

func runGUI() int {
	runtime.LockOSThread()
	// only one setup at a time
	if h, _, e := pCreateMutex.Call(0, 0, uintptr(unsafe.Pointer(utf16p(`Local\ResonaSetup-aeliok`)))); h != 0 && e == syscall.Errno(183) {
		return 0
	}
	hi, _, _ := pGetModuleHandle.Call(0)
	app.inst = hi
	app.existing = exists(filepath.Join(installDir(), appName+".exe"))

	cur, _, _ := pLoadCursor.Call(0, 32512) // IDC_ARROW
	big, _, _ := pLoadImage.Call(hi, 1, 1, 32, 32, 0)
	sml, _, _ := pLoadImage.Call(hi, 1, 1, 16, 16, 0)
	cls := utf16p("ResonaSetupWnd")
	wc := wndClassEx{size: uint32(unsafe.Sizeof(wndClassEx{})), wndProc: syscall.NewCallback(wndProc), instance: hi, icon: big, iconSm: sml, cursor: cur, className: cls}
	pRegisterClassEx.Call(uintptr(unsafe.Pointer(&wc)))

	// size of the screen → centre the window (the real DPI is known once the window exists)
	sw, _, _ := pGetSystemMetrics.Call(0)
	sh, _, _ := pGetSystemMetrics.Call(1)
	app.dpi = 96
	w, h := int(app.s(winW)), int(app.s(winH))
	x, y := (int(sw)-w)/2, (int(sh)-h)/2
	const wsPopup, wsMinimize = 0x80000000, 0x00020000
	const exApp = 0x00040000
	hw, _, _ := pCreateWindowEx.Call(exApp, uintptr(unsafe.Pointer(cls)), uintptr(unsafe.Pointer(utf16p(appName+" Setup"))),
		wsPopup|wsMinimize, uintptr(x), uintptr(y), uintptr(w), uintptr(h), 0, 0, hi, 0)
	if hw == 0 {
		return 1
	}
	app.hwnd = hw
	d := uintptr(0)
	if pGetDpiForWindow.Find() == nil { // Windows 10 1607+
		d, _, _ = pGetDpiForWindow.Call(hw)
	}
	if d >= 96 {
		app.dpi = int32(d)
		if app.dpi != 96 { // resize/centre again with the right scale
			w, h = int(app.s(winW)), int(app.s(winH))
			pSetWindowPos.Call(hw, 0, uintptr((int(sw)-w)/2), uintptr((int(sh)-h)/2), uintptr(w), uintptr(h), 0x0004|0x0010) // NOZORDER|NOACTIVATE
		}
	}
	app.icon, _, _ = pLoadImage.Call(hi, 1, 1, uintptr(app.s(72)), uintptr(app.s(72)), 0) // IMAGE_ICON from our own resources (id 1)

	// rounded corners + soft shadow + dark title area (Windows 11), harmless on older systems
	pref := int32(2)
	pDwmSetWindowAttr.Call(hw, 33, uintptr(unsafe.Pointer(&pref)), 4)
	border := uint32(0x00262626)
	pDwmSetWindowAttr.Call(hw, 34, uintptr(unsafe.Pointer(&border)), 4)
	margins := [4]int32{1, 1, 1, 1}
	pDwmExtendFrame.Call(hw, uintptr(unsafe.Pointer(&margins)))

	pShowWindow.Call(hw, 5)
	pUpdateWindow.Call(hw)
	pSetForeground.Call(hw)
	pSetTimer.Call(hw, 1, 16, 0)

	var m msgT
	for {
		r, _, _ := pGetMessage.Call(uintptr(unsafe.Pointer(&m)), 0, 0, 0)
		if int32(r) <= 0 {
			break
		}
		pTranslateMessage.Call(uintptr(unsafe.Pointer(&m)))
		pDispatchMessage.Call(uintptr(unsafe.Pointer(&m)))
	}
	if app.page == pgDone && app.opts.launch && app.errMsg == "" {
		startResona()
	}
	return 0
}

func redraw() { pInvalidateRect.Call(app.hwnd, 0, 0) }

// ───────────────────────────── window procedure ─────────────────────────────

func loword(v uintptr) int32 { return int32(int16(v & 0xFFFF)) }
func hiword(v uintptr) int32 { return int32(int16((v >> 16) & 0xFFFF)) }

func (u *ui) hitAt(x, y int32) int {
	for _, h := range u.layout() {
		if x >= h.r.l && x < h.r.r && y >= h.r.t && y < h.r.b {
			return h.id
		}
	}
	return idNone
}

func wndProc(hwnd, msg, wParam, lParam uintptr) uintptr {
	u := app
	switch uint32(msg) {
	case wmEraseBkgnd:
		return 1
	case wmPaint:
		u.paint()
		return 0
	case wmNcHitTest:
		pt := point{loword(lParam), hiword(lParam)}
		pScreenToClient.Call(hwnd, uintptr(unsafe.Pointer(&pt)))
		if pt.y >= 0 && pt.y < u.s(46) && u.hitAt(pt.x, pt.y) == idNone {
			return 2 // HTCAPTION: drag the window by its top strip
		}
		return 1
	case wmSetCursor:
		cur := uintptr(32512) // IDC_ARROW
		if u.hover != idNone && u.enabled(u.hover) {
			cur = 32649 // IDC_HAND
		}
		c, _, _ := pLoadCursor.Call(0, cur)
		pSetCursor.Call(c)
		return 1
	case wmMouseMove:
		id := u.hitAt(loword(lParam), hiword(lParam))
		if !u.tracking {
			tme := trackMouse{size: uint32(unsafe.Sizeof(trackMouse{})), flags: 2, hwnd: hwnd} // TME_LEAVE
			pTrackMouseEvent.Call(uintptr(unsafe.Pointer(&tme)))
			u.tracking = true
		}
		if id != u.hover {
			u.hover = id
			redraw()
		}
		return 0
	case wmMouseLeave:
		u.tracking = false
		if u.hover != idNone {
			u.hover = idNone
			redraw()
		}
		return 0
	case wmLButtonDown:
		u.down = u.hitAt(loword(lParam), hiword(lParam))
		redraw()
		return 0
	case wmLButtonUp:
		id := u.hitAt(loword(lParam), hiword(lParam))
		d := u.down
		u.down = idNone
		redraw()
		if id != idNone && id == d && u.enabled(id) {
			u.activate(id)
		}
		return 0
	case wmKeyDown:
		switch wParam {
		case 0x0D: // Enter
			u.activate(idPrimary)
		case 0x1B: // Esc
			u.activate(idClose)
		}
		return 0
	case wmTimer:
		u.tick()
		return 0
	case wmDone:
		u.mu.Lock()
		if u.errMsg != "" {
			u.page = pgFailed
		} else {
			u.page = pgDone
		}
		u.mu.Unlock()
		redraw()
		return 0
	case wmDpiChanged:
		u.dpi = int32(wParam & 0xFFFF)
		for _, f := range u.fonts {
			pDeleteObject.Call(f)
		}
		u.fonts = nil
		r := *(**rect)(unsafe.Pointer(&lParam)) // lParam carries a pointer to the suggested RECT
		pSetWindowPos.Call(hwnd, 0, uintptr(r.l), uintptr(r.t), uintptr(r.r-r.l), uintptr(r.b-r.t), 0x0004|0x0010)
		redraw()
		return 0
	case wmClose:
		u.activate(idClose)
		return 0
	case wmDestroy:
		pKillTimer.Call(hwnd, 1)
		pPostQuitMessage.Call(0)
		return 0
	}
	r, _, _ := pDefWindowProc.Call(hwnd, msg, wParam, lParam)
	return r
}

func (u *ui) enabled(id int) bool {
	return u.page != pgWorking || id == idClose // only "close" works while files are being written
}

func (u *ui) activate(id int) {
	switch id {
	case idClose:
		if u.page == pgWorking {
			if msgBox("Setup is still running.\n\nStop it now? Resona will finish installing the next time you start it.", "Resona Setup", 0x34) != 6 { // YESNO|EXCLAMATION
				return
			}
			killResona()
		}
		pDestroyWindow.Call(u.hwnd)
	case idSecondary:
		pDestroyWindow.Call(u.hwnd)
	case idDesktop:
		u.opts.desktop = !u.opts.desktop
		redraw()
	case idLaunch:
		u.opts.launch = !u.opts.launch
		redraw()
	case idPrimary:
		switch u.page {
		case pgWelcome:
			u.startInstall()
		case pgDone, pgFailed:
			pDestroyWindow.Call(u.hwnd)
		}
	}
}

func (u *ui) startInstall() {
	u.mu.Lock()
	u.page, u.text, u.target, u.shown = pgWorking, "Starting…", 0, 0
	u.mu.Unlock()
	redraw()
	o := u.opts
	go func() {
		warn, err := doInstall(o, func(t string, p float64) {
			u.mu.Lock()
			u.text, u.target = t, p
			u.mu.Unlock()
		})
		u.mu.Lock()
		u.warn = warn
		if err != nil {
			u.errMsg = err.Error()
		}
		u.mu.Unlock()
		pPostMessage.Call(u.hwnd, wmDone, 0, 0)
	}()
}

// Smooth the progress bar (about 60 fps) and drive the shimmer.
func (u *ui) tick() {
	u.mu.Lock()
	defer u.mu.Unlock()
	if u.page != pgWorking {
		return
	}
	u.phase += 0.016
	t := u.target
	if t < 0 { // unknown duration: crawl slowly towards 90 %
		t = 0.9
		u.shown += (t - u.shown) * 0.004
	} else {
		u.shown += (t - u.shown) * 0.12
	}
	redraw()
}

// ───────────────────────────── layout ─────────────────────────────

func (u *ui) layout() []hit {
	s := u.s
	W := s(winW)
	H := s(winH)
	var hs []hit
	hs = append(hs, hit{idClose, rect{W - s(46), 0, W, s(40)}})
	btnH, btnW := s(layout.BtnH), s(layout.BtnW)
	by := H - s(layout.BottomPad) - btnH
	switch u.page {
	case pgWelcome:
		hs = append(hs, hit{idDesktop, rect{s(40), s(layout.CheckTop), W - s(40), s(layout.CheckTop) + s(layout.CheckH)}})
		hs = append(hs, hit{idPrimary, rect{W - s(40) - btnW, by, W - s(40), by + btnH}})
		hs = append(hs, hit{idSecondary, rect{W - s(40) - 2*btnW - s(12), by, W - s(40) - btnW - s(12), by + btnH}})
	case pgDone:
		hs = append(hs, hit{idLaunch, rect{s(40), s(250), W - s(40), s(250) + s(28)}})
		hs = append(hs, hit{idPrimary, rect{W - s(40) - btnW, by, W - s(40), by + btnH}})
	case pgFailed:
		hs = append(hs, hit{idPrimary, rect{W - s(40) - btnW, by, W - s(40), by + btnH}})
	}
	return hs
}

// ───────────────────────────── painting ─────────────────────────────

func (u *ui) font(key string, px int32, weight int32, face string) uintptr {
	if u.fonts == nil {
		u.fonts = map[string]uintptr{}
	}
	if f, ok := u.fonts[key]; ok {
		return f
	}
	// height < 0 → character height in pixels; quality 5 = CLEARTYPE_QUALITY
	f, _, _ := pCreateFont.Call(uintptr(-px), 0, 0, 0, uintptr(weight), 0, 0, 0, 1, 0, 0, 5, 0, uintptr(unsafe.Pointer(utf16p(face))))
	u.fonts[key] = f
	return f
}

type canvas struct {
	dc uintptr
	u  *ui
}

func (c canvas) fill(r rect, col uintptr) {
	b, _, _ := pCreateSolidBrush.Call(col)
	pFillRect.Call(c.dc, uintptr(unsafe.Pointer(&r)), b)
	pDeleteObject.Call(b)
}

// Rounded rectangle; fill/line == ^0 means "none".
func (c canvas) round(r rect, rad int32, fillCol, lineCol uintptr, lw int32) {
	var br, pen uintptr
	if fillCol == ^uintptr(0) {
		br, _, _ = pGetStockObject.Call(5) // NULL_BRUSH
	} else {
		br, _, _ = pCreateSolidBrush.Call(fillCol)
	}
	if lineCol == ^uintptr(0) {
		pen, _, _ = pGetStockObject.Call(8) // NULL_PEN
	} else {
		pen, _, _ = pCreatePen.Call(0, uintptr(lw), lineCol)
	}
	ob, _, _ := pSelectObject.Call(c.dc, br)
	op, _, _ := pSelectObject.Call(c.dc, pen)
	pRoundRect.Call(c.dc, uintptr(r.l), uintptr(r.t), uintptr(r.r), uintptr(r.b), uintptr(rad), uintptr(rad))
	pSelectObject.Call(c.dc, ob)
	pSelectObject.Call(c.dc, op)
	if fillCol != ^uintptr(0) {
		pDeleteObject.Call(br)
	}
	if lineCol != ^uintptr(0) {
		pDeleteObject.Call(pen)
	}
}

func (c canvas) text(s string, r rect, font, col uintptr, flags uintptr) {
	pSelectObject.Call(c.dc, font)
	pSetTextColor.Call(c.dc, col)
	p := utf16p(s)
	// DT_NOPREFIX so that "&" is drawn as it is
	pDrawText.Call(c.dc, uintptr(unsafe.Pointer(p)), ^uintptr(0), uintptr(unsafe.Pointer(&r)), flags|0x800)
}

// Height that a text needs when it is wrapped to the given width.
func (c canvas) measure(s string, w int32, font uintptr) int32 {
	pSelectObject.Call(c.dc, font)
	r := rect{0, 0, w, 0}
	pDrawText.Call(c.dc, uintptr(unsafe.Pointer(utf16p(s))), ^uintptr(0), uintptr(unsafe.Pointer(&r)), 0x10|0x400|0x800) // DT_WORDBREAK|DT_CALCRECT|DT_NOPREFIX
	return r.b
}

// Text with letter spacing (the aggressive, expanded look of the wordmark).
func (c canvas) spaced(s string, x, y int32, font, col uintptr, sp int32) int32 {
	pSelectObject.Call(c.dc, font)
	pSetTextColor.Call(c.dc, col)
	for _, ch := range s {
		w := utf16.Encode([]rune{ch})
		pTextOut.Call(c.dc, uintptr(x), uintptr(y), uintptr(unsafe.Pointer(&w[0])), uintptr(len(w)))
		var sz struct{ cx, cy int32 }
		pGetTextExtent.Call(c.dc, uintptr(unsafe.Pointer(&w[0])), uintptr(len(w)), uintptr(unsafe.Pointer(&sz)))
		x += sz.cx + sp
	}
	return x
}

// Horizontal gradient across the four brand colours, from x0 to x1.
func (c canvas) gradient(r rect, shift float64) {
	n := 4
	verts := make([]triVertex, 0, n+1)
	rects := make([]gradRect, 0, n)
	w := float64(r.r - r.l)
	for i := 0; i < n; i++ {
		col := cGrad[(i+int(shift))%4]
		verts = append(verts, triVertex{x: r.l + int32(w*float64(i)/float64(n)), y: r.t, red: uint16(col[0]) << 8, green: uint16(col[1]) << 8, blue: uint16(col[2]) << 8})
	}
	last := cGrad[(n+int(shift))%4]
	verts = append(verts, triVertex{x: r.r, y: r.b, red: uint16(last[0]) << 8, green: uint16(last[1]) << 8, blue: uint16(last[2]) << 8})
	// GradientFill wants two vertices per rectangle (upper-left, lower-right)
	var vv []triVertex
	for i := 0; i < n; i++ {
		a, b := verts[i], verts[i+1]
		b.y = r.b
		a.y = r.t
		vv = append(vv, a, b)
		rects = append(rects, gradRect{uint32(2 * i), uint32(2*i + 1)})
	}
	pGradientFill.Call(c.dc, uintptr(unsafe.Pointer(&vv[0])), uintptr(len(vv)), uintptr(unsafe.Pointer(&rects[0])), uintptr(len(rects)), 0) // GRADIENT_FILL_RECT_H
}

func (c canvas) checkbox(r rect, on, hot bool) {
	s := c.u.s
	box := rect{r.l, r.t + (r.b-r.t-s(20))/2, r.l + s(20), r.t + (r.b-r.t-s(20))/2 + s(20)}
	if on {
		c.round(box, s(7), cWhite, ^uintptr(0), 0)
		pen, _, _ := pCreatePen.Call(0, uintptr(s(2)), cBlack)
		op, _, _ := pSelectObject.Call(c.dc, pen)
		pts := [3]point{{box.l + s(5), box.t + s(10)}, {box.l + s(9), box.t + s(14)}, {box.l + s(15), box.t + s(6)}}
		pPolyline.Call(c.dc, uintptr(unsafe.Pointer(&pts[0])), 3)
		pSelectObject.Call(c.dc, op)
		pDeleteObject.Call(pen)
	} else {
		lc := cFaint
		if hot {
			lc = cDim
		}
		c.round(box, s(7), cBlack, lc, s(2))
	}
}

func (c canvas) button(r rect, label string, primary, hot, down bool) {
	s := c.u.s
	f := c.u.font("btn", s(13), 800, "Segoe UI")
	if primary {
		col := cWhite
		if down {
			col = rgb(190, 190, 200)
		} else if hot {
			col = rgb(228, 228, 236)
		}
		c.round(r, s(14), col, ^uintptr(0), 0)
		c.text(label, r, f, cBlack, 0x1|0x4|0x20) // DT_CENTER|DT_VCENTER|DT_SINGLELINE
	} else {
		lc := cFaint
		if hot {
			lc = cDim
		}
		c.round(r, s(14), cBlack, lc, s(2))
		c.text(label, r, f, cWhite, 0x1|0x4|0x20)
	}
}

func (u *ui) paint() {
	var ps paintStruct
	hdc, _, _ := pBeginPaint.Call(u.hwnd, uintptr(unsafe.Pointer(&ps)))
	defer pEndPaint.Call(u.hwnd, uintptr(unsafe.Pointer(&ps)))
	var cr rect
	pGetClientRect.Call(u.hwnd, uintptr(unsafe.Pointer(&cr)))
	W, H := cr.r, cr.b

	mem, _, _ := pCreateCompatDC.Call(hdc)
	bmp, _, _ := pCreateCompatBmp.Call(hdc, uintptr(W), uintptr(H))
	old, _, _ := pSelectObject.Call(mem, bmp)
	defer func() {
		pBitBlt.Call(hdc, 0, 0, uintptr(W), uintptr(H), mem, 0, 0, 0x00CC0020) // SRCCOPY
		pSelectObject.Call(mem, old)
		pDeleteObject.Call(bmp)
		pDeleteDC.Call(mem)
	}()
	pSetBkMode.Call(mem, 1) // TRANSPARENT
	c := canvas{mem, u}
	s := u.s
	c.fill(rect{0, 0, W, H}, cBlack)

	// top strip: small wordmark and the close button
	title := u.font("tiny", s(10), 800, "Segoe UI")
	c.spaced("RESONA  SETUP", s(40), s(15), title, cDim, s(2))
	hot := u.hover == idClose
	xc := cDim
	if hot {
		xc = cWhite
	}
	cx, cy := W-s(23), s(20)
	pen, _, _ := pCreatePen.Call(0, uintptr(s(2)), xc)
	op, _, _ := pSelectObject.Call(mem, pen)
	for _, ln := range [2][4]int32{{-5, -5, 5, 5}, {-5, 5, 5, -5}} {
		pts := [2]point{{cx + s(float64(ln[0])), cy + s(float64(ln[1]))}, {cx + s(float64(ln[2])), cy + s(float64(ln[3]))}}
		pPolyline.Call(mem, uintptr(unsafe.Pointer(&pts[0])), 2)
	}
	pSelectObject.Call(mem, op)
	pDeleteObject.Call(pen)

	big := u.font("big", s(40), 900, "Segoe UI Black")
	h2 := u.font("h2", s(26), 900, "Segoe UI Black")
	body := u.font("body", s(14), 400, "Segoe UI")
	semi := u.font("semi", s(14), 600, "Segoe UI Semibold")
	small := u.font("small", s(12), 400, "Segoe UI")
	capt := u.font("cap", s(10), 800, "Segoe UI")
	hs := u.layout()
	isHot := func(id int) bool { return u.hover == id }

	left := s(40)
	switch u.page {
	case pgWelcome:
		if u.icon != 0 {
			pDrawIconEx.Call(mem, uintptr(left), uintptr(s(66)), u.icon, uintptr(s(72)), uintptr(s(72)), 0, 0, 3)
		}
		c.spaced("RESONA", left+s(92), s(66), big, cWhite, s(3))
		ver := "v" + appVer + "  ·  © " + author
		c.text(ver, rect{left + s(94), s(118), W - s(40), s(140)}, small, cDim, 0x20)
		c.text("Download music from YouTube, SoundCloud and Spotify links — with cover art — and play it in a clean pure-black player.",
			rect{left, s(164), W - s(40), s(214)}, body, rgb(205, 205, 214), 0x10) // DT_WORDBREAK
		c.text("INSTALL TO", rect{left, s(222), W - s(40), s(236)}, capt, cDim, 0x20)
		c.text(installDir(), rect{left, s(238), W - s(40), s(258)}, body, cWhite, 0x20|0x4000) // DT_SINGLELINE|DT_PATH_ELLIPSIS
		for _, h := range hs {
			if h.id == idDesktop {
				c.checkbox(h.r, u.opts.desktop, isHot(idDesktop))
				c.text("Create a desktop shortcut", rect{h.r.l + s(32), h.r.t, h.r.r, h.r.b}, semi, cWhite, 0x4|0x20)
			}
		}
		// the note sits right above the buttons, however many rows the font needs (never under them)
		note := "The first start downloads Python, FFmpeg and a few libraries (about 150 MB), so an internet connection is needed once. Nothing needs administrator rights."
		noteH := c.measure(note, W-2*left, small)
		noteBottom := cr.b - s(layout.BottomPad) - s(layout.BtnH) - s(layout.NoteGap)
		c.text(note, rect{left, noteBottom - noteH, W - left, noteBottom}, small, cDim, 0x10)
		lbl := "Install"
		if u.existing {
			lbl = "Update"
		}
		for _, h := range hs {
			switch h.id {
			case idPrimary:
				c.button(h.r, lbl, true, isHot(idPrimary), u.down == idPrimary && isHot(idPrimary))
			case idSecondary:
				c.button(h.r, "Cancel", false, isHot(idSecondary), false)
			}
		}
	case pgWorking:
		u.mu.Lock()
		txt, shown := u.text, u.shown
		u.mu.Unlock()
		c.spaced("INSTALLING", left, s(96), h2, cWhite, s(2))
		c.text(txt, rect{left, s(160), W - s(40), s(220)}, body, rgb(205, 205, 214), 0x10)
		bar := rect{left, s(244), W - s(40), s(244) + s(10)}
		c.round(bar, s(10), cPanel, cLine, 1)
		fw := int32(float64(bar.r-bar.l-s(4)) * clamp01(shown))
		if fw > s(10) {
			c.gradient(rect{bar.l + s(2), bar.t + s(2), bar.l + s(2) + fw, bar.b - s(2)}, 0)
		}
		c.text("Please keep this window open. A second window may show the download progress.", rect{left, s(276), W - s(40), s(320)}, small, cDim, 0x10)
	case pgDone:
		c.spaced("ALL SET", left, s(96), h2, cWhite, s(2))
		msg := "Resona is installed. You can open it from the Start menu" + map[bool]string{true: " or the desktop", false: ""}[u.opts.desktop] + "."
		c.text(msg, rect{left, s(150), W - s(40), s(190)}, body, rgb(205, 205, 214), 0x10)
		if u.warn != "" {
			c.text(u.warn, rect{left, s(190), W - s(40), s(240)}, small, rgb(251, 191, 36), 0x10)
		}
		for _, h := range hs {
			switch h.id {
			case idLaunch:
				c.checkbox(h.r, u.opts.launch, isHot(idLaunch))
				c.text("Start Resona now", rect{h.r.l + s(32), h.r.t, h.r.r, h.r.b}, semi, cWhite, 0x4|0x20)
			case idPrimary:
				c.button(h.r, "Finish", true, isHot(idPrimary), u.down == idPrimary && isHot(idPrimary))
			}
		}
	case pgFailed:
		c.spaced("SETUP FAILED", left, s(96), h2, cRed, s(2))
		c.text(u.errMsg, rect{left, s(150), W - s(40), s(250)}, body, rgb(205, 205, 214), 0x10)
		for _, h := range hs {
			if h.id == idPrimary {
				c.button(h.r, "Close", true, isHot(idPrimary), u.down == idPrimary && isHot(idPrimary))
			}
		}
	}
}

func clamp01(v float64) float64 {
	if v < 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}
