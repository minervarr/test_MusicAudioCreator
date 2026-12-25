// The faithful PCM (ReferencePcm, docs/23): its kernel against the direct formula, and its samples against the brute-force
// integral of the same definition (ReferenceDsd::integrate with the kernel evaluated directly at every node, not by Taylor).
#undef NDEBUG
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <string>

#include "nava/parser.hh"
#include "nava/reference.hh"
using namespace nava;

namespace {
constexpr int N = ReferencePcm::kHalfWidth;
constexpr double beta = ReferencePcm::kBeta;

long double i0_of_v(long double v) {   // I0(beta sqrt(v)) = sum (K v)^m / (m!)^2, valid for v < 0 too (long double: 64 bits)
    const long double kv = beta * beta / 4.0L * v;
    long double s = 1.0L, t = 1.0L;
    for (int m = 1; m < 160; ++m) {
        t *= kv / ((long double)m * m);
        s += t;
        if (std::fabs(t) < std::fabs(s) * 1e-22L) break;
    }
    return s;
}
// h(s) directly, in double
// h(k - th) directly in long double; sin(pi (k - th)) = -(-1)^k sin(pi th) keeps every digit for large k
long double h_direct(std::int64_t k, long double th) {
    const long double pi = 3.141592653589793238462643383279502884L;
    const long double s = static_cast<long double>(k) - th;
    long double sinc;
    if (std::fabs(s) < 1e-9L) sinc = 1.0L - (pi * s) * (pi * s) / 6.0L;
    else sinc = ((k & 1) ? 1.0L : -1.0L) * std::sin(pi * th) / (pi * s);
    const long double r = s / N;
    return sinc * (i0_of_v(1.0L - r * r) - 1.0L) / (i0_of_v(1.0L) - 1.0L);
}
}  // namespace

int main() {
    // a classic tone with an attack corner, and a short filtered saw with vibrato (the continuous synthesis, with wave jumps)
    auto doc = parse("NAVA 1\nunidad 1\n"
                     "tono inicio=1/50 duracion=1/10 frecuencia=1000 volumen=-6 posicion=0.2 armonicos=1:1,2:1/2,7:1/7 envolvente=1/200,1/100,0.7,1/50\n"
                     "tono inicio=1/20 duracion=1/20 frecuencia=440 volumen=-9 posicion=-0.4\n"
                     "     onda=sierra filtro=pasabajos corte=3000 resonancia=0.9 lfo=tono:6:30 envolvente=1/400,1/100,0.8,1/100\n");
    assert(doc);
    const std::uint32_t fs = 44100;
    ReferencePcm pcm(*doc, fs);

    // 1. the stored Taylor series is the kernel
    double worst_k = 0.0;
    for (std::int64_t k : {0, 1, -1, 2, 7, -40, 123, 4567, -19999, 19999, 20000, -20000})
        for (double th : {-0.5, -0.31, -0.07, 0.0, 0.13, 0.4999, 0.5}) {
            const long double direct = h_direct(k, th);
            const Dd v = pcm.kernel(k, th);
            const double e = static_cast<double>(std::fabs(((long double)v.hi + (long double)v.lo) - direct));
            worst_k = std::max(worst_k, e);
            if (e > 1e-15) std::fprintf(stderr, "k %lld th %g: serie %.17g directa %.17g\n", static_cast<long long>(k), th, pcm.kernel(k, th).to_double(), (double)direct);
        }
    std::printf("nucleo del PCM fiel: serie de Taylor contra la formula directa, peor diferencia %.2e\n", worst_k);
    assert(worst_k < 1e-18);

    // 2. samples against the brute-force integral of the same definition
    ReferenceDsd ref(*doc, fs, 1);
    for (std::int64_t n0 : {std::int64_t(880), std::int64_t(2210), std::int64_t(-3)}) {
        constexpr int B = 4;
        Dd yl[B], yr[B];
        double bd[B];
        ReferenceStats st;
        pcm.eval(n0, B, yl, yr, bd, &st);
        std::fprintf(stderr, "PCM fiel listo: %llu tramos, %llu mitades\n", (unsigned long long)st.pieces, (unsigned long long)st.halvings);
        Dd bl[B], br[B];
        auto weights = [&](std::int64_t i, double th, double* w) {
            for (int j = 0; j < B; ++j) {
                const std::int64_t k = n0 + j - i;
                if (k < -N || k > N) { w[j] = 0.0; continue; }
                w[j] = static_cast<double>(h_direct(k, th));
            }
        };
        ReferenceStats sb;
        ref.integrate(n0 - N, n0 + B - 1 + N, B, weights, 1e-15, bl, br, &sb);
        std::fprintf(stderr, "fuerza bruta lista: %llu tramos, %llu mitades\n", (unsigned long long)sb.pieces, (unsigned long long)sb.halvings);
        for (int j = 0; j < B; ++j) {
            const double e = std::max(std::fabs((yl[j] - bl[j]).to_double()), std::fabs((yr[j] - br[j]).to_double()));
            std::printf("muestra %lld: PCM fiel %.17g, fuerza bruta %.17g, diferencia %.2e, cota declarada %.2e\n",
                        static_cast<long long>(n0 + j), yl[j].to_double(), bl[j].to_double(), e, bd[j]);
            assert(e < 1e-13);
            assert(bd[j] < 1e-20);
        }
    }
    // 3. the same bits however the work is split (what the threads of the exporter do): one block of 8 against two of 4
    {
        Dd a_l[8], a_r[8], b_l[8], b_r[8];
        double ab[8], bb[8];
        pcm.eval(2205, 8, a_l, a_r, ab);
        pcm.eval(2205, 4, b_l, b_r, bb);
        pcm.eval(2209, 4, b_l + 4, b_r + 4, bb + 4);
        for (int j = 0; j < 8; ++j) assert(a_l[j].hi == b_l[j].hi && a_l[j].lo == b_l[j].lo && a_r[j].hi == b_r[j].hi && a_r[j].lo == b_r[j].lo && ab[j] == bb[j]);
        std::printf("PCM fiel: los mismos bits (doble-doble y cota) en un bloque de 8 que en dos de 4\n");
    }
    return 0;
}
