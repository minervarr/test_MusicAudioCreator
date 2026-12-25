// Medida de la fase 2 de la meta (docs/21 punto 2, docs/23): que forma de hacer el borde de banda del PCM se acerca mas a la
// curva IDEAL, la funcion completa del .nava pasada por un pasabajos perfecto en fs/2 y muestreada.
//
// Referencia de fuerza bruta: y(n) = integral de x(t) h(n - t) dt (t en muestras), x la funcion COMPLETA (ReferenceDsd: todos los
// armonicos, forma cerrada de la sintesis, cortes exactos en esquinas y saltos), h = seno cardinal de fs/2 por una ventana de
// Kaiser de +-N muestras (beta 30: rizado y rechazo ~1e-14, unos -280 dB; transicion de ~(273/(2.285*2N))/(2 pi) fs de ancho
// alrededor de fs/2). Se calcula dos veces, con N y N/2: la diferencia dice cuanto de la medida es de la ventana y no del metodo.
//
// Candidatas, en las mismas muestras:
//   A  el camino PCM de hoy: valor puntual (nucleo 0), armonicos solo bajo fs/2 por su frecuencia instantanea (Sampler, double)
//   B  valor puntual de la funcion completa, sin banda (todo lo de arriba de fs/2 se pliega)
//   Ck integral de la funcion completa contra el B-spline de orden k (k = 1..4) a la tasa fs
//
// Compilar (desde la raiz, con la version release ya construida):
//   c++ -std=c++23 -O2 -ffp-contract=off -Iinclude -Isrc tools/medidas/borde_de_banda.cc build/linux_release/libnava.a -lpthread -o build/borde_de_banda
//   build/borde_de_banda examples/lacrimosa/v1-fiel.nava 44100 [bloques] [N]
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "nava/parser.hh"
#include "nava/reference.hh"
#include "nava/sampler.hh"
using namespace nava;

namespace {
constexpr int kB = 32;   // consecutive samples per block
constexpr double kBeta = 30.0;

double bessel_i0(double x) {
    double s = 1.0, t = 1.0;
    const double q = 0.25 * x * x;
    for (int k = 1; k < 200; ++k) {
        t *= q / (double(k) * k);
        s += t;
        if (t < s * 1e-18) break;
    }
    return s;
}

// y(n0 .. n0 + kB - 1) through the Kaiser-windowed sinc of half width N samples
void ideal(const ReferenceDsd& ref, std::int64_t n0, std::int64_t N, std::vector<Dd>& L, std::vector<Dd>& R, double& worst_piece) {
    const double i0b = bessel_i0(kBeta);
    L.assign(kB, Dd(0.0)); R.assign(kB, Dd(0.0));
    auto weights = [&](std::int64_t i, double th, double* w) {
        const double sth = std::sin(M_PI * th);
        for (int j = 0; j < kB; ++j) {
            const std::int64_t k = n0 + j - i;
            const double s = static_cast<double>(k) - th;
            if (std::fabs(s) >= static_cast<double>(N)) { w[j] = 0.0; continue; }
            // sin(pi s) = sin(pi k - pi th) = -(-1)^k sin(pi th): exact integer part, no loss for large k
            double sinc;
            if (std::fabs(s) < 1e-6) sinc = 1.0 - (M_PI * s) * (M_PI * s) / 6.0;
            else sinc = ((k & 1) ? sth : -sth) / (M_PI * s);
            const double r = s / static_cast<double>(N);
            w[j] = sinc * bessel_i0(kBeta * std::sqrt(std::max(0.0, 1.0 - r * r))) / i0b;
        }
    };
    ReferenceStats st;
    ref.integrate(n0 - N - 1, n0 + kB + N, kB, weights, 1e-15, L.data(), R.data(), &st);
    worst_piece = st.worst_bound;
}

double db(double v) { return v > 0 ? 20.0 * std::log10(v) : -400.0; }
}  // namespace

int main(int argc, char** argv) {
    if (argc < 3) { std::fprintf(stderr, "uso: borde_de_banda archivo.nava tasa [bloques] [N]\n"); return 2; }
    std::ifstream in(argv[1]);
    std::stringstream ss; ss << in.rdbuf();
    auto doc = parse(ss.str());
    if (!doc) { std::fprintf(stderr, "error de lectura %d:%d %s\n", doc.error().line, doc.error().column, doc.error().message.c_str()); return 1; }
    const std::uint32_t fs = static_cast<std::uint32_t>(std::atoi(argv[2]));
    const int nblocks = argc > 3 ? std::atoi(argv[3]) : 12;
    const std::int64_t N = argc > 4 ? std::atoll(argv[4]) : 20000;

    ReferenceDsd ref(*doc, fs, 1);
    std::vector<std::unique_ptr<ReferenceDsd>> refk;
    for (int k = 1; k <= 4; ++k) refk.push_back(std::make_unique<ReferenceDsd>(*doc, fs, k));
    Sampler sam(*doc, fs);
    const std::int64_t frames = static_cast<std::int64_t>(sam.frames());

    // blocks: half at tone starts (the attack corner), half spread evenly (deterministic)
    std::vector<std::int64_t> starts;
    const std::size_t nt = doc->tones.size();
    for (int b = 0; b < nblocks; ++b) {
        std::int64_t n0;
        if (b % 2 == 0 && nt > 0) {
            const Tone& t = doc->tones[(static_cast<std::size_t>(b) * 7919u) % nt];
            n0 = static_cast<std::int64_t>(std::floor(to_double(t.start) * fs)) - kB / 4;
        } else {
            n0 = static_cast<std::int64_t>((b + 0.5) / nblocks * static_cast<double>(frames));
        }
        starts.push_back(std::clamp<std::int64_t>(n0, 0, frames - kB));
    }

    const char* names[] = {"A  hoy (nucleo 0, armonicos bajo fs/2)", "B  valor puntual, funcion completa sin banda",
                           "C1 B-spline 1, funcion completa", "C2 B-spline 2, funcion completa", "C3 B-spline 3, funcion completa",
                           "C4 B-spline 4, funcion completa"};
    constexpr int kc = 6;
    struct Out { double worst[kc] = {}; double sum2[kc] = {}; double win = 0.0, piece = 0.0, peak = 0.0; std::int64_t at[kc] = {}; };
    std::vector<Out> outs(starts.size());
    std::atomic<std::size_t> next{0};
    auto work = [&]() {
        for (std::size_t b; (b = next++) < starts.size();) {
            const std::int64_t n0 = starts[b];
            std::vector<Dd> yl, yr, yl2, yr2;
            double wp = 0.0, wp2 = 0.0;
            ideal(ref, n0, N, yl, yr, wp);
            ideal(ref, n0, N / 2, yl2, yr2, wp2);
            double cl[kc][kB], cr[kc][kB];
            sam.eval(static_cast<std::uint64_t>(n0), kB, cl[0], cr[0]);
            for (int j = 0; j < kB; ++j) {
                Dd l, r;
                ref.value_at(n0 + j, Dd(0.0), l, r);
                cl[1][j] = l.to_double(); cr[1][j] = r.to_double();
            }
            for (int k = 1; k <= 4; ++k) {
                Dd l[kB], r[kB];
                double bl[kB], br[kB];
                refk[k - 1]->eval_dd(static_cast<std::uint64_t>(n0), kB, 1e-24, l, r, bl, br);
                for (int j = 0; j < kB; ++j) { cl[1 + k][j] = l[j].to_double(); cr[1 + k][j] = r[j].to_double(); }
            }
            Out& o = outs[b];
            o.piece = std::max(wp, wp2);
            for (int j = 0; j < kB; ++j) {
                o.win = std::max({o.win, std::fabs((yl[j] - yl2[j]).to_double()), std::fabs((yr[j] - yr2[j]).to_double())});
                o.peak = std::max({o.peak, std::fabs(yl[j].to_double()), std::fabs(yr[j].to_double())});
                for (int c = 0; c < kc; ++c) {
                    const double e = std::max(std::fabs((Dd(cl[c][j]) - yl[j]).to_double()), std::fabs((Dd(cr[c][j]) - yr[j]).to_double()));
                    o.sum2[c] += e * e;
                    if (e > o.worst[c]) { o.worst[c] = e; o.at[c] = n0 + j; }
                }
            }
            std::fprintf(stderr, "bloque %zu (muestra %lld) listo\n", b, static_cast<long long>(n0));
        }
    };
    const unsigned nth = std::max(1u, std::min<unsigned>(std::thread::hardware_concurrency(), static_cast<unsigned>(starts.size())));
    std::vector<std::thread> th;
    for (unsigned t = 0; t < nth; ++t) th.emplace_back(work);
    for (auto& t : th) t.join();

    std::printf("%s a %u Hz: %zu bloques de %d muestras; ventana +-%lld muestras (y +-%lld para comprobar)\n", argv[1], fs, starts.size(), kB,
                static_cast<long long>(N), static_cast<long long>(N / 2));
    double win = 0.0, piece = 0.0, peak = 0.0;
    for (const Out& o : outs) { win = std::max(win, o.win); piece = std::max(piece, o.piece); peak = std::max(peak, o.peak); }
    std::printf("referencia: pico en las muestras medidas %.4f; diferencia entre las dos ventanas %.2e (%.1f dBFS); peor cota de tramo %.1e\n",
                peak, win, db(win), piece);
    std::printf("%-46s %14s %14s   %s\n", "candidata", "peor (dBFS)", "rms (dBFS)", "peor en la muestra");
    for (int c = 0; c < kc; ++c) {
        double w = 0.0, s2 = 0.0; std::int64_t at = 0;
        for (const Out& o : outs) { s2 += o.sum2[c]; if (o.worst[c] > w) { w = o.worst[c]; at = o.at[c]; } }
        const double rms = std::sqrt(s2 / (static_cast<double>(outs.size()) * kB));
        std::printf("%-46s %14.1f %14.1f   %lld (%.4f s)\n", names[c], db(w), db(rms), static_cast<long long>(at), static_cast<double>(at) / fs);
    }
    std::printf("bloques:");
    for (auto s : starts) std::printf(" %lld", static_cast<long long>(s));
    std::printf("\n");
    return 0;
}
