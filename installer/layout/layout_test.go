package layout

import "testing"

// The note under "Create a desktop shortcut" was painted over the Cancel / Update buttons.
func TestNoteNeverTouchesButtons(t *testing.T) {
	for rows := 1; rows <= NoteMaxRows; rows++ {
		if !NoteFits(rows) {
			t.Errorf("a note of %d rows does not fit between the checkbox (ends %d) and the buttons (start %d)",
				rows, NoteTopLimit(), ButtonTop())
		}
	}
	if NoteBottom() >= ButtonTop() {
		t.Errorf("the note ends at %d, the buttons start at %d", NoteBottom(), ButtonTop())
	}
}

func TestButtonsInsideWindow(t *testing.T) {
	if ButtonTop()+BtnH+BottomPad != WinH {
		t.Error("buttons are not where the window expects them")
	}
	if 2*BtnW+BtnGap+2*Margin > WinW {
		t.Error("two buttons do not fit in the width of the window")
	}
}
