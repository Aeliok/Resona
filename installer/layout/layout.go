// Package layout holds the measurements of the installer window (logical pixels at 96 dpi) so that they can be
// checked by a test: the window is drawn by hand, so nothing else stops two things from being painted on top of
// each other.
package layout

const (
	WinW, WinH = 560, 440 // window size
	Margin     = 40       // left and right margin of the content
	BtnW, BtnH = 132, 40  // buttons
	BtnGap     = 12       // space between two buttons
	BottomPad  = 28       // space below the buttons

	// welcome page
	CheckTop    = 268 // "Create a desktop shortcut"
	CheckH      = 28
	NoteGap     = 14 // note → buttons
	NoteMaxRows = 3  // the note is written to fit in two rows; three is the most any font setting should produce
	NoteRowH    = 17 // height of one row of 12 px Segoe UI text, rounded up
)

// ButtonTop is the y position of the top of the buttons.
func ButtonTop() int { return WinH - BottomPad - BtnH }

// NoteBottom is where the note under the checkbox ends: right above the buttons.
func NoteBottom() int { return ButtonTop() - NoteGap }

// NoteTopLimit is the lowest y the note may start at without touching the checkbox.
func NoteTopLimit() int { return CheckTop + CheckH + 8 }

// NoteFits reports whether a note of the given number of rows fits between the checkbox and the buttons.
func NoteFits(rows int) bool { return NoteBottom()-rows*NoteRowH >= NoteTopLimit() }
