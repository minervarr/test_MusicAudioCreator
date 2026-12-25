#undef NDEBUG
#include <cassert>
#include <cstring>
#include <print>
#include <vector>
#include "nava/nava_c.h"
#include "nava/parser.hh"
#include "nava/render.hh"

int main() {
    const char* t = "NAVA 0\ntono inicio=0 duracion=1/2 frecuencia=440 posicion=0.3\n";
    char err[128] = {};
    nava_doc* d = nava_open(t, std::strlen(t), err, sizeof err);
    assert(d);
    assert(nava_duration_frames(d, 48000) == 24000);
    std::vector<double> a(2000), b(2000);
    nava_render(d, 48000, 100, 1000, a.data());
    auto doc = nava::parse(t).value();
    nava::render(doc, 48000, 100, 1000, b);
    assert(a == b);
    nava_close(d);
    const char* bad = "NAVA 0\ntono inicio=0\n";
    assert(!nava_open(bad, std::strlen(bad), err, sizeof err));
    assert(std::strstr(err, "linea 2"));
    std::println("c api ok");
}
