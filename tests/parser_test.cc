#undef NDEBUG
#include <cassert>
#include <print>
#include <string>
#include "nava/parser.hh"
using namespace nava;

static ParseError err(const char* text) {
    auto d = parse(text);
    assert(!d.has_value());
    return d.error();
}

int main() {
    const char* ok =
        "NAVA 0\n"
        "unidad 5/6          # un pulso\n"
        "tono inicio=0 duracion=3/2 frecuencia=293.66\n"
        "     volumen=-18dB posicion=-0.3\n"
        "     armonicos=1:1,2:1/2,3:1/4 envolvente=1/10,1/5,0.7,1/2\n";
    auto d = parse(ok);
    assert(d.has_value());
    assert(d->unit == (Rational{5, 6}));
    assert(d->tones.size() == 1);
    const Tone& t = d->tones[0];
    assert(t.start == (Rational{0, 1}));
    assert(t.duration == (Rational{5, 4}));  // 3/2 * 5/6
    assert(t.frequency == (Rational{14683, 50}));
    assert(t.volume_db == -18.0 && t.position == -0.3);
    assert(t.harmonics.size() == 3 && t.harmonics[1].n == 2 && t.harmonics[1].amplitude == 0.5);
    assert(t.envelope.attack == (Rational{1, 10}) && t.envelope.sustain == 0.7 && t.envelope.release == (Rational{1, 2}));

    // header only -> empty document; CRLF, BOM, comments read the same
    assert(parse("NAVA 0\n").value().tones.empty());
    auto crlf = parse("\xEF\xBB\xBF# c\r\nNAVA 0\r\n# nota\r\ntono inicio=0 duracion=1 frecuencia=440 # x\r\n");
    assert(crlf.has_value() && crlf->tones.size() == 1);

    // errors with line/column
    assert(err("").line == 1);
    assert(err("tono inicio=0\n").line == 1);
    auto e = err("NAVA 0\ntono inicio=0 duracion=1 frecuencia=440 color=rojo\n");
    assert(e.line == 2 && e.column == 41);
    e = err("NAVA 0\ntono inicio=0 duracion=0 frecuencia=440\n");
    assert(e.line == 2 && e.column == 24);
    e = err("NAVA 0\ntono inicio=0 duracion=1 frecuencia=440 posicion=1.5\n");
    assert(e.line == 2 && e.column == 50);
    e = err("NAVA 0\ntono inicio=1/0 duracion=1 frecuencia=440\n");
    assert(e.line == 2 && e.column == 13);
    assert(err("NAVA 0\ntono inicio=0 duracion=1\n").line == 2);  // missing frecuencia
    assert(err("NAVA 0\n  continuacion\n").line == 2);
    assert(err("NAVA 0\ntono inicio=0 duracion=1 frecuencia=440\nunidad 2\n").line == 3);
    std::println("parser ok");
}
