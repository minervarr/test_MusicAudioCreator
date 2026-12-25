// The digital instruments (docs/26, docs/28): organ, piano, viola and synthesizer.
//  1. ORACLE: the double-double value of each instrument (through the faithful reference, ReferenceDsd::value_at) against an
//     INDEPENDENT oracle per instrument (instrumentos/<name>/oraculo.py: Python decimal at 70 digits, partial sums instead of the
//     closed forms, its own quadrature for the damper, the halo and the viola's phase). Values in tests/data/oraculo_<name>.txt.
//  2. RATE GUARDIAN: the same instant read at 48 kHz (frame n) and at 96 kHz (frame 2n) gives exactly the same value, in the precise
//     path and in the preview path.
//  3. TWO PATHS: the preview (double) agrees with the precise value to 1e-9.
//  4. The format: what the parser refuses.
//  5. Certified values: a short stretch of real DSD reference values around the corners has small error bounds.
#undef NDEBUG
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "nava/parser.hh"
#include "nava/precision.hh"
#include "nava/reference.hh"
#include "nava/render.hh"

using namespace nava;

#ifndef NAVA_SOURCE_DIR
#error NAVA_SOURCE_DIR must be defined
#endif

static std::string slurp(const std::string& rel) {
    std::ifstream in(std::string(NAVA_SOURCE_DIR) + "/" + rel, std::ios::binary);
    assert(in && "no se pudo abrir un archivo de datos");
    std::stringstream ss; ss << in.rdbuf();
    return ss.str();
}

static Document doc_of(const std::string& rel) {
    auto d = parse(slurp(rel));
    if (!d) { std::printf("%s: error %d:%d %s\n", rel.c_str(), d.error().line, d.error().column, d.error().message.c_str()); std::exit(1); }
    return *d;
}

static void oracle(const char* name, double tol) {
    const Document doc = doc_of(std::string("tests/data/oraculo_") + name + ".nava");
    ReferenceDsd ref(doc, 44100, 1);
    std::istringstream in(slurp(std::string("tests/data/oraculo_") + name + ".txt"));
    std::string line;
    double worst = 0.0, peak = 0.0;
    int count = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ls(line);
        long long n; std::string a, b, c, d;
        ls >> n >> a >> b >> c >> d;
        const Dd L(std::strtod(a.c_str(), nullptr), std::strtod(b.c_str(), nullptr));
        const Dd R(std::strtod(c.c_str(), nullptr), std::strtod(d.c_str(), nullptr));
        Dd l, r;
        ref.value_at(n, Dd(0.0), l, r);
        const double e = std::max(std::fabs((l - L).to_double()), std::fabs((r - R).to_double()));
        if (e > tol) std::printf("  %s n=%lld: L %.17g oraculo %.17g, R %.17g oraculo %.17g, error %.3e\n", name, n, l.to_double(),
                                 L.to_double(), r.to_double(), R.to_double(), e);
        worst = std::max(worst, e);
        peak = std::max({peak, std::fabs(L.hi), std::fabs(R.hi)});
        ++count;
    }
    std::printf("%s: %d valores del oraculo independiente; error maximo %.2e (pico %.3f), tolerancia %.0e\n", name, count, worst, peak, tol);
    assert(count > 0 && worst <= tol);
}

static void guardian_and_paths(const char* name) {
    const Document doc = doc_of(std::string("tests/data/oraculo_") + name + ".nava");
    ReferenceDsd r48(doc, 48000, 1), r96(doc, 96000, 1);
    const std::uint64_t frames = duration_frames(doc, 48000);
    std::vector<double> p48(2 * frames), p96(4 * frames);
    render(doc, 48000, 0, frames, p48);
    render(doc, 96000, 0, 2 * frames, p96);
    double worst_paths = 0.0;
    int checked = 0;
    for (std::uint64_t n = 0; n < frames; n += 97) {
        Dd a, b, c, d;
        r48.value_at(static_cast<std::int64_t>(n), Dd(0.0), a, b);
        r96.value_at(static_cast<std::int64_t>(2 * n), Dd(0.0), c, d);
        assert(a.hi == c.hi && a.lo == c.lo && b.hi == d.hi && b.lo == d.lo);   // precise: exactly the same instant, same value
        assert(p48[2 * n] == p96[4 * n] && p48[2 * n + 1] == p96[4 * n + 1]);   // preview: the same
        worst_paths = std::max({worst_paths, std::fabs(p48[2 * n] - a.to_double()), std::fabs(p48[2 * n + 1] - b.to_double())});
        ++checked;
    }
    std::printf("%s: guardian de la tasa (48 y 96 kHz) identico en %d instantes, en los dos caminos; vista previa contra preciso %.2e\n",
                name, checked, worst_paths);
    assert(worst_paths < 1e-9);
}

static void refused(const char* text, const char* what) {
    auto d = parse(text);
    if (d) { std::printf("se esperaba un error: %s\n", what); assert(false); }
}

int main() {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    oracle("organo", 1e-26);
    oracle("piano", 1e-26);
    oracle("viola", 1e-26);
    oracle("sinte", 1e-26);
    for (const char* n : {"organo", "piano", "viola", "sinte"}) guardian_and_paths(n);

    refused("NAVA 0\norgano inicio=0 duracion=1 frecuencia=440\n", "organo pide NAVA 1");
    refused("NAVA 1\norgano inicio=0 duracion=1 frecuencia=440 registros=trompa:8\n", "registro desconocido");
    refused("NAVA 1\norgano inicio=0 duracion=1 frecuencia=440 registros=flauta:0\n", "pies 0");
    refused("NAVA 1\npiano inicio=0 duracion=1 frecuencia=440 caida=0\n", "caida infinita");
    refused("NAVA 1\npedal inicio=0 fin=2\npedal inicio=1 fin=3\n", "pedales solapados");
    refused("NAVA 1\npedal inicio=0 fin=1 subida=1 bajada=1/2\n", "trapecio que no cabe");
    refused("NAVA 1\nexpresion inicio=0 fin=2 desde=-6 hasta=0\nexpresion inicio=1 fin=3\n", "cajas solapadas");
    refused("NAVA 1\nexpresion inicio=0 fin=1 desde=-6 hasta=-3\nexpresion inicio=1 fin=2 desde=-9 hasta=0\n", "caja que salta (al empezar)");
    refused("NAVA 1\nexpresion inicio=1 fin=2 desde=-9 hasta=0\nexpresion inicio=0 fin=1 desde=-6 hasta=-3\n", "caja que salta (al terminar)");
    refused("NAVA 1\nviola inicio=0 duracion=1 frecuencia=440 ligado=1/10\n", "ligado sin desde");
    refused("NAVA 1\nviola inicio=0 duracion=1 frecuencia=440 presion=1.5\n", "presion fuera de rango");
    refused("NAVA 1\nsinte inicio=0 duracion=1 frecuencia=440 ataque=0\n", "sinte que empieza con un salto");
    refused("NAVA 1\nsinte inicio=0 duracion=1 frecuencia=440 liberacion=0\n", "sinte que termina con un salto");
    refused("NAVA 1\nsinte inicio=0 duracion=1 frecuencia=440 sostenido=0.5\n", "sostenido sin caida");
    refused("NAVA 1\nsinte inicio=0 duracion=1 frecuencia=440 brillo=0.99\n", "brillo fuera de rango");
    refused("NAVA 1\nsinte inicio=0 duracion=1 frecuencia=440 onda=triangulo\n", "onda desconocida");
    refused("NAVA 1\nsinte inicio=0 duracion=1 frecuencia=440 desafinar=10\n", "desafinar sin voces");
    {   // pedals of different kinds may overlap; any pitch is valid
        auto d = parse("NAVA 1\npedal inicio=0 fin=2\npedal tipo=tonal inicio=1 fin=3\npiano inicio=0 duracion=1 frecuencia=1/7\n");
        assert(d && d->pedales.size() == 2 && d->piano.size() == 1);
        auto c = parse("NAVA 1\nexpresion inicio=0 fin=1 desde=-6 hasta=-3\nexpresion inicio=1 fin=2 desde=-3 hasta=0\n");
        assert(c && c->expresion.size() == 2);   // stretches that meet at the same level are fine
    }
    std::printf("formato: 17 lineas invalidas rechazadas\n");

    // certified DSD reference values around the corners (attack, release, pedal edges)
    for (const char* name : {"organo", "piano", "viola", "sinte"}) {
        const Document doc = doc_of(std::string("tests/data/oraculo_") + name + ".nava");
        ReferenceDsd ref(doc, 44100 * 64, 3);
        std::vector<double> l(256), r(256);
        ReferenceStats st;
        const std::uint64_t first = static_cast<std::uint64_t>(0.05 * 44100 * 64) - 128;   // 50 ms: an attack end / corner region
        ref.eval(first, 256, l.data(), r.data(), &st);
        double pk = 0.0;
        for (std::size_t i = 0; i < 256; ++i) pk = std::max({pk, std::fabs(l[i]), std::fabs(r[i])});
        std::printf("%s: 256 bits DSD64 certificados (pico %.3f), cota peor %.2e, %llu piezas, %llu reintentos, %llu inciertos\n", name, pk,
                    st.worst_bound, static_cast<unsigned long long>(st.pieces), static_cast<unsigned long long>(st.retried),
                    static_cast<unsigned long long>(st.uncertain));
        assert(pk > 0.0 && st.worst_bound < 1e-20);
    }
    return 0;
}
