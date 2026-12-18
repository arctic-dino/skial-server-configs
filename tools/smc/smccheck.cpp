// Parse files with SourceMod's SMC parser (smc_parser.cpp: SourceMod's own code) the way the
// servers read them: SMCParser.ParseFile, which FF2's ConfigMap uses. For each file that fails,
// print "FILE:LINE:COLUMN: message" and exit 1.
//
// A quote not closed on its line is no error to SMC: it ends the string at the line end and
// keeps the quote in it (key "b", value "1 for: "b" "1). That is reported too: a key, value or
// section name that starts with a quote. So that an escaped quote (\") at the start of a
// value is not taken for one, each quote after a backslash is swapped for a byte SMC keeps as it
// is (an unknown escape) before parsing; parse errors and their lines and columns stay SMC's own.
#include <string>
#include "smc_parser.cpp"

// As TextParsers.cpp's RawStreamReader
struct RawStream { const char *stream; size_t length; size_t pos; };
static bool RawStreamReader(void *stream, char *buffer, size_t maxlength, unsigned int *read)
{
	RawStream *rs = (RawStream *)stream;
	if (rs->pos >= rs->length)
		return false;
	size_t remaining = rs->length - rs->pos;
	if (remaining > maxlength) remaining = maxlength;
	memcpy(buffer, &rs->stream[rs->pos], remaining);
	rs->pos += remaining;
	*read = (unsigned int)remaining;
	return (rs->pos <= rs->length);
}

static bool ReadFile(const char *path, std::string &out)
{
	FILE *fp = fopen(path, "rb");
	if (!fp) return false;
	char buf[65536];
	size_t n;
	while ((n = fread(buf, 1, sizeof(buf), fp)) > 0) out.append(buf, n);
	bool ok = !ferror(fp);
	fclose(fp);
	return ok;
}

// A quote right after a backslash -> \x01. SMC's own rule: such a quote never ends a string,
// even after an escaped backslash ("x\\" does not close), so the parse is the same.
static void MaskQuoteEscapes(std::string &s)
{
	for (size_t i = 1; i < s.size(); i++)
		if (s[i] == '"' && s[i - 1] == '\\')
			s[i] = '\x01';
}

struct Listener : ITextListener_SMC {
	unsigned int bad_line = 0;   // the first string with an unclosed quote
	const char *bad_what = nullptr;
	void Check(const SMCStates *states, const char *s, const char *what) {
		if (!bad_line && s && s[0] == '"') { bad_line = states->line; bad_what = what; }
	}
	SMCResult ReadSMC_NewSection(const SMCStates *states, const char *name) override {
		Check(states, name, "section name");
		return SMCResult_Continue;
	}
	SMCResult ReadSMC_KeyValue(const SMCStates *states, const char *key, const char *value) override {
		Check(states, key, "key");
		Check(states, value, "value");
		return SMCResult_Continue;
	}
};

int main(int argc, char **argv)
{
	int bad = 0;
	for (int i = 1; i < argc; i++) {
		std::string text;
		if (!ReadFile(argv[i], text)) { printf("%s:0:0: cannot open the file\n", argv[i]); bad = 1; continue; }
		MaskQuoteEscapes(text);
		RawStream rs = { text.data(), text.size(), 0 };
		Listener listener;
		SMCStates states = {0, 0};
		SMCError err = ParseStream_SMC(&rs, RawStreamReader, &listener, &states);
		if (err != SMCError_Okay) {
			const char *msg = GetSMCErrorString(err);
			printf("%s:%u:%u: %s\n", argv[i], states.line, states.col, msg ? msg : "unknown error");
			bad = 1;
		} else if (listener.bad_line) {
			printf("%s:%u:0: a %s's quote is not closed on its line (SourceMod loads it with the quote in it)\n",
			       argv[i], listener.bad_line, listener.bad_what);
			bad = 1;
		}
	}
	return bad;
}
