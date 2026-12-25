// Double-double path of the PCM export (integer widths above 53 bits): it must agree with the double path to rounding, and with an
// INDEPENDENT arbitrary-precision oracle (BigFixed, 256 fractional bits) to ~1e-30; the 64-bit integers it writes must be the
// oracle's rounding, which a 53-bit computation cannot reproduce.
#undef NDEBUG   // the asserts ARE the test: keep them in the release build too
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <sstream>
#include <string>

#include "nava/parser.hh"
#include "nava/precision.hh"
#include "nava/sampler.hh"
#include "nava/wav.hh"
using namespace nava;
__extension__ typedef __int128 i128;

static BigFixed oracle_gain(double db, int P) { return (BigFixed::from_double(db, P) * BigFixed::ln10(P)).div_small(20).exp(); }

int main() {
    auto d = parse("NAVA 0\ntono inicio=1/100 duracion=3/50 frecuencia=440.5 volumen=-7.25 posicion=0.3\n"
                   "tono inicio=0 duracion=1/20 frecuencia=261.63 volumen=-3 posicion=-0.6\n");
    assert(d);
    const std::uint32_t fs = 96000;
    Sampler s(*d, fs, SamplerOptions{});
    assert(s.supports_precise());
    const std::uint64_t N = 4000;

    // 1. against the double path
    std::vector<double> l(N), r(N);
    std::vector<Dd> ld(N), rd(N);
    s.eval(0, N, l.data(), r.data());
    s.eval_precise(0, N, ld.data(), rd.data());
    double worst = 0, peak = 0;
    for (std::uint64_t i = 0; i < N; ++i) {
        worst = std::max({worst, std::fabs(l[i] - ld[i].to_double()), std::fabs(r[i] - rd[i].to_double())});
        peak = std::max(peak, std::fabs(l[i]));
    }
    std::printf("doble-doble vs doble: diferencia maxima %.2e (pico %.3f)\n", worst, peak);
    assert(peak > 0.1 && worst < 1e-14);

    // 2. against the oracle, in a frame well inside the sustain of the first tone (envelope = sustain), the second tone silent or not
    //    (the sum of both tones is what the sampler returns, so the oracle sums both)
    const int P = 256;
    const std::uint64_t n = 2000;   // 20.8 ms: both tones sound; attack and decay of the defaults are over
    auto expected = [&](bool right) {
        BigFixed total(P);
        for (const Tone& t : d->tones) {
            const i128 modulus = static_cast<i128>(t.frequency.den) * fs;
            // envelope at this frame, from the exact times: the level is the sustain only if attack and decay are over
            const Rational tr = Rational{static_cast<std::int64_t>(n), static_cast<std::int64_t>(fs)} - t.start;
            if (tr < Rational{0, 1} || !(tr < t.duration)) continue;
            assert(!(tr < t.envelope.attack + t.envelope.decay));   // the oracle only handles the sustain stretch
            BigFixed sum(P);
            for (const Harmonic& h : t.harmonics) {
                const i128 pn = static_cast<i128>(t.frequency.num) * h.n;
                const i128 ph = (pn * static_cast<i128>(n)) % modulus;
                sum = sum + BigFixed::from_double(h.amplitude, P) * BigFixed::from_ratio(ph, modulus, P).sin2pi();
            }
            const BigFixed cyc = (BigFixed::from_double(t.position, P) + BigFixed::from_int(1, P)).shifted(-3);
            const BigFixed pan = right ? cyc.sin2pi() : cyc.cos2pi();
            total = total + sum * BigFixed::from_double(t.envelope.sustain, P) * oracle_gain(t.volume_db, P) * pan;
        }
        return total;
    };
    Dd L, R;
    s.eval_precise(n, 1, &L, &R);
    for (bool right : {false, true}) {
        const BigFixed e = expected(right);
        const Dd got = right ? R : L;
        const BigFixed diff = got.hi == 0.0 && got.lo == 0.0 ? e : (BigFixed::from_double(got.hi, P) + BigFixed::from_double(got.lo, P)) - e;
        const double err = std::fabs(diff.to_double());
        std::printf("doble-doble vs oraculo (%s): error %.2e (valor %.6f)\n", right ? "derecho" : "izquierdo", err, e.to_double());
        assert(std::fabs(e.to_double()) > 0.01 && err < 1e-29);
    }

    // 3. the 64-bit integer written is the oracle's rounding (a 53-bit value cannot give it)
    const BigFixed e = expected(false);
    const BigFixed scaled = e * (BigFixed::from_int(1, P).shifted(63) - BigFixed::from_int(1, P));
    // round to nearest of the exact value: the integer part of (scaled + 1/2), for a positive value
    assert(!e.negative());
    const BigFixed half = BigFixed::from_int(1, P).shifted(-1);
    const BigFixed up = scaled + half;
    std::int64_t q_oracle = 0;
    {   // the integer part, bit by bit from the top (the value is below 2^63)
        BigFixed rest = up;
        for (int b = 62; b >= 0; --b) {
            const BigFixed bit = BigFixed::from_int(1, P).shifted(b);
            if (rest.compare(bit) >= 0) { rest = rest - bit; q_oracle += std::int64_t{1} << b; }
        }
    }
    std::ostringstream os;
    {
        WavWriter w(os, fs, WavFormat{64, false}, 1);
        const Dd both[2] = {L, R};
        w.write_precise(std::span<const Dd>(both, 2), Dd(1.0));
    }
    const std::string bytes = os.str();
    std::uint64_t u = 0;
    for (int i = 0; i < 8; ++i) u |= static_cast<std::uint64_t>(static_cast<unsigned char>(bytes[bytes.size() - 16 + i])) << (8 * i);
    const std::int64_t q_file = static_cast<std::int64_t>(u);
    std::printf("entero de 64 bits escrito %lld, redondeo del oraculo %lld\n", (long long)q_file, (long long)q_oracle);
    std::fflush(stdout);
    assert(q_file == q_oracle);
    // the double path loses the low bits: its integer generally differs from the oracle's (it is a 53-bit number scaled)
    const std::int64_t q_double = static_cast<std::int64_t>(std::llroundl(static_cast<long double>(l[n]) * (std::ldexp(1.0L, 63) - 1.0L)));
    std::printf("el camino de doble precision da %lld (diferencia %lld unidades)\n", (long long)q_double, (long long)(q_double - q_oracle));

    // 4. full scale and its edges: +1 and -1 map to +-(2^63 - 1); anything beyond throws and is never clipped
    auto write_one = [&](Dd v) {
        std::ostringstream o;
        WavWriter w(o, fs, WavFormat{64, false}, 1);
        const Dd pair[2] = {v, Dd(0.0)};
        w.write_precise(std::span<const Dd>(pair, 2), Dd(1.0));
        const std::string b = o.str();
        std::uint64_t x = 0;
        for (int i = 0; i < 8; ++i) x |= static_cast<std::uint64_t>(static_cast<unsigned char>(b[b.size() - 16 + i])) << (8 * i);
        return static_cast<std::int64_t>(x);
    };
    assert(write_one(Dd(1.0)) == INT64_MAX);
    assert(write_one(Dd(-1.0)) == -INT64_MAX);
    // 0.25 + 3 * 2^-62 needs 60 bits: times (2^63 - 1) it is 2^61 + 5.75 - tiny, which rounds to 2^61 + 6; a 53-bit value (0.25) gives 2^61
    assert(write_one(Dd(0.25, 3.0 * std::ldexp(1.0, -62))) == (std::int64_t{1} << 61) + 6);
    assert(write_one(Dd(0.25)) == (std::int64_t{1} << 61));
    bool threw = false;
    try { write_one(Dd(1.0, 1e-20)); } catch (const std::domain_error&) { threw = true; }
    assert(threw);
    std::printf("pcm_precise ok: doble-doble == doble a %.1e, == oraculo de 256 bits a 1e-29, enteros de 64 bits exactos, bordes sin recorte\n", worst);
}
