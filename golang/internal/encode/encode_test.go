package encode

import "testing"

func TestEncode(t *testing.T) {
	cases := []struct {
		in    string
		allow Allow
		want  string
	}{
		{"home/me/a.zip", Path, "home/me/a.zip"},
		{"a b#c?d%e'f", Path, "a%20b%23c%3Fd%25e%27f"},
		{"Zone.Identifier", Path, "Zone.Identifier"},
		{"doc.txt:Zone.Identifier", Path, "doc.txt:Zone.Identifier"},
		{"Samsung SSD 980", Query, "Samsung%20SSD%20980"},
		{"md5:::ab,sha256:::cd", Query, "md5:::ab,sha256:::cd"},
		{"a=b&c+d", Query, "a%3Db%26c%2Bd"},
		{"\xff\x00é", Path, "%FF%00%C3%A9"},
		{"~tilde-._", Query, "~tilde-._"},
		{"bucket-x", Authority, "bucket-x"},
	}
	for _, c := range cases {
		if got := Encode(c.in, c.allow); got != c.want {
			t.Errorf("Encode(%q) = %q, want %q", c.in, got, c.want)
		}
	}
}

func TestDecodeRoundTrip(t *testing.T) {
	for _, in := range []string{"", "plain", "a b#c?d%e'f", "\xff\x00é/x:y"} {
		enc := Encode(in, Path)
		got, err := Decode(enc)
		if err != nil || got != in {
			t.Errorf("round trip %q -> %q -> %q (%v)", in, enc, got, err)
		}
	}
	if _, err := Decode("%4"); err == nil {
		t.Error("truncated escape accepted")
	}
	if _, err := Decode("%zz"); err == nil {
		t.Error("bad escape accepted")
	}
	if got, _ := Decode("%7e%41"); got != "~A" {
		t.Errorf("got %q", got)
	}
}
