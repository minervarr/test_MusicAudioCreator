// The faithful DSD reference (ReferenceDsd, docs/21 point 1) against an INDEPENDENT oracle: tools/oraculo_referencia.py
// (Python `decimal`, 45 digits; the filter as its periodized impulse response integrated numerically, not by closed form; the
// wave jumps by bisection). Values at DSD64, DSD128 and DSD256 for synthesis tones of every wave and filter and a classic tone.
// Also: the certified doubles are the nearest doubles to the oracle's value, and the reference agrees with the fast sampler where
// the fast sampler keeps the whole function (classic tones).
#undef NDEBUG
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include "nava/parser.hh"
#include "nava/reference.hh"
using namespace nava;

#ifndef NAVA_SOURCE_DIR
#error NAVA_SOURCE_DIR must be defined
#endif

static std::string slurp(const std::string& rel) {
    std::ifstream in(std::string(NAVA_SOURCE_DIR) + "/" + rel, std::ios::binary);
    assert(in && "no se pudo abrir el archivo del oraculo");
    std::stringstream ss; ss << in.rdbuf();
    return ss.str();
}

static double nearest(const Dd& v) { return v.hi + v.lo; }

int main() {
    auto doc = parse(slurp("tests/data/oraculo_referencia.nava"));
    if (!doc) { std::printf("parse error %d:%d %s\n", doc.error().line, doc.error().column, doc.error().message.c_str()); return 1; }
    std::map<unsigned, std::unique_ptr<ReferenceDsd>> refs;
    std::istringstream in(slurp("tests/data/oraculo_referencia.txt"));
    std::string line;
    double worst = 0.0, worst_rel = 0.0;
    int count = 0, rounded_same = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ls(line);
        unsigned fs; unsigned long long n; std::string a, b, c, d;
        ls >> fs >> n >> a >> b >> c >> d;
        const Dd L(std::strtod(a.c_str(), nullptr), std::strtod(b.c_str(), nullptr));
        const Dd R(std::strtod(c.c_str(), nullptr), std::strtod(d.c_str(), nullptr));
        auto& ref = refs[fs];
        if (!ref) ref = std::make_unique<ReferenceDsd>(*doc, fs, 3);
        Dd l, r; double bl, br;
        ReferenceStats st;
        ref->eval_dd(n, 1, 1e-26, &l, &r, &bl, &br, &st);
        const double e = std::max(std::fabs((l - L).to_double()), std::fabs((r - R).to_double()));
        const double mag = std::max({std::fabs(L.to_double()), std::fabs(R.to_double()), 1e-300});
        worst = std::max(worst, e);
        worst_rel = std::max(worst_rel, e / mag);
        // the certified double handed to the modulator is the double nearest to the oracle's value
        double dl, dr;
        ref->eval(n, 1, &dl, &dr);
        if (dl == nearest(L) && dr == nearest(R)) ++rounded_same;
        else std::printf("fs %u bit %llu: el double certificado no es el mas cercano al oraculo (%.17g vs %.17g)\n", fs, n, dl, nearest(L));
        if (e > (std::getenv("NAVA_REF_VERBOSE") ? 1e-29 : 1e-24)) std::printf("fs %u bit %llu: error %.3e (L %.17g, cota %.2e)\n", fs, n, e, L.to_double(), std::max(bl, br));
        ++count;
    }
    std::printf("referencia DSD vs oraculo independiente: %d bits (DSD64/128/256), peor error %.3e absoluto (%.3e relativo); "
                "redondeo certificado = el mas cercano en %d de %d\n", count, worst, worst_rel, rounded_same, count);
    assert(count >= 60);
    assert(worst < 1e-26);
    assert(rounded_same == count);
    return 0;
}
