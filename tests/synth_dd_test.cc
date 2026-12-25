// The continuous synthesis in double-double (SynthTone::value_dd) against an INDEPENDENT oracle: tools/oraculo_sintesis.py
// (Python `decimal`, 90 digits, its own Gauss-Legendre quadrature for the vibrato phase). The values are in tests/data/.
#undef NDEBUG
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include "nava/parser.hh"
#include "nava/precision.hh"
#include "nava/sampler.hh"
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

int main() {
    const unsigned fs = 44100;
    auto doc = parse(slurp("tests/data/oraculo_sintesis.nava"));
    if (!doc) { std::printf("parse error %d:%d %s\n", doc.error().line, doc.error().column, doc.error().message.c_str()); return 1; }
    SamplerOptions so;
    so.kernel = 0;
    so.band_hz = 8000.0;
    Sampler s(*doc, fs, so);
    assert(s.supports_precise());

    std::istringstream in(slurp("tests/data/oraculo_sintesis.txt"));
    std::string line;
    double worst = 0.0, worst_vs_double = 0.0, peak = 0.0;
    int count = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ls(line);
        unsigned long long n; std::string a, b, c, d;
        ls >> n >> a >> b >> c >> d;
        const Dd L(std::strtod(a.c_str(), nullptr), std::strtod(b.c_str(), nullptr));
        const Dd R(std::strtod(c.c_str(), nullptr), std::strtod(d.c_str(), nullptr));
        Dd l, r;
        s.eval_precise(n, 1, &l, &r);
        const double e = std::max(std::fabs((l - L).to_double()), std::fabs((r - R).to_double()));
        worst = std::max(worst, e);
        peak = std::max({peak, std::fabs(L.to_double()), std::fabs(R.to_double())});
        // the 53-bit path (Hermite phase grid, error ~1e-12 in the phase) must agree with the same function to its tolerance
        double dl = 0, dr = 0;
        s.eval(n, 1, &dl, &dr);
        worst_vs_double = std::max(worst_vs_double, std::max(std::fabs(dl - l.to_double()), std::fabs(dr - r.to_double())));
        ++count;
        if (e > 1e-28) std::printf("cuadro %llu: error %.3e (L %.17g)\n", n, e, L.to_double());
    }
    std::printf("synth_dd: %d valores del oraculo; error maximo contra el oraculo de 90 digitos %.2e (pico %.3f); contra el camino de 53 bits %.2e\n",
                count, worst, peak, worst_vs_double);
    assert(count >= 25);
    assert(worst < 1e-28);
    assert(worst_vs_double < 1e-8);
    return 0;
}
