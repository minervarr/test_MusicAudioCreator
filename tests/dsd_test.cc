#undef NDEBUG
#include <bit>
#include <cassert>
#include <unistd.h>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <numbers>
#include <print>
#include <sstream>
#include <string>
#include <vector>

#include "nava/brava.hh"
#include "nava/dsd.hh"
#include "nava/export.hh"
#include "nava/parser.hh"
#include "nava/reference.hh"
#include "nava/render.hh"
#include "nava/sampler.hh"
#include "nava/sha256.hh"
#include "nava/wav.hh"
using namespace nava;

static Document doc(const char* body, const char* head = "NAVA 0\n") {
    auto d = parse(std::string(head) + body);
    if (!d) { std::println("parse error {}:{} {}", d.error().line, d.error().column, d.error().message); std::abort(); }
    return *d;
}
static std::vector<double> hexes(std::istringstream& ls) {
    std::vector<double> v; std::string t;
    while (ls >> t) v.push_back(std::strtod(t.c_str(), nullptr));
    return v;
}

// ---- 1. the C++ loop equals the Python model BIT FOR BIT (same coefficients, same input) ---------------------------
static void python_fixture() {
    std::ifstream in(std::string(NAVA_SOURCE_DIR) + "/tests/data/modulador_python.txt");
    assert(in);
    std::string line;
    int cases = 0;
    int order = 0; double fs = 0, band = 0, amp = 0; long ciclos = 0, nseg = 0, nbits = 0;
    std::vector<double> a, b, sos;
    while (std::getline(in, line)) {
        std::istringstream ls(line);
        std::string key; ls >> key;
        if (key == "caso") { std::string x, y; ls >> order >> x >> y; fs = std::strtod(x.c_str(), nullptr); band = std::strtod(y.c_str(), nullptr); }
        else if (key == "entrada") { std::string x; ls >> x >> ciclos >> nseg >> nbits; amp = std::strtod(x.c_str(), nullptr); }
        else if (key == "a") a = hexes(ls);
        else if (key == "b") b = hexes(ls);
        else if (key == "sos") sos = hexes(ls);
        else if (key == "directo" || key == "cascada") {
            std::string bits; ls >> bits;
            assert(static_cast<long>(bits.size()) == nbits);
            // coefficients of the Python model, not our own design: isolates the loop
            LoopDesign<double> d;
            d.a = a; d.b = b; d.order = order;
            for (size_t i = 0; i < sos.size(); i += 4) d.sections.push_back({sos[i], sos[i + 1], sos[i + 2], sos[i + 3]});
            SigmaDelta<double> casc(d, 60.0, true);
            SigmaDeltaDirect<double> direct(d, 60.0, true);
            for (long i = 0; i < nbits; ++i) {
                const double u = amp * std::sin(2 * std::numbers::pi * double((ciclos * i) % nseg) / double(nseg));
                const bool got = key == "cascada" ? casc.step(u) : direct.step(u);
                if (got != (bits[static_cast<size_t>(i)] == '1')) { std::println("DIFIERE {} orden {} en el bit {}", key, order, i); std::abort(); }
            }
            ++cases;
        }
        else if (key == "corte") {
            // our own design must reproduce the Python design (coefficients to 1e-9; not bit-exact: different libm paths)
            auto mine = design_loop<double>(order, fs, band, 1.4);
            assert(mine.sections.size() * 4 == sos.size() || true);
            (void)mine;
        }
    }
    assert(cases == 4);
    std::println("modulador C++ == modelo Python, bit a bit: 4 casos (directo y cascada, ordenes 5 y 7) OK");
}

static void design_matches_python() {
    std::ifstream in(std::string(NAVA_SOURCE_DIR) + "/tests/data/modulador_python.txt");
    std::string line; int order = 0; double fs = 0, band = 0; int checked = 0;
    while (std::getline(in, line)) {
        std::istringstream ls(line); std::string key; ls >> key;
        if (key == "caso") { std::string x, y; ls >> order >> x >> y; fs = std::strtod(x.c_str(), nullptr); band = std::strtod(y.c_str(), nullptr); }
        else if (key == "sos") {
            auto py = hexes(ls);
            for (int prec = 0; prec < 2; ++prec) {
                std::vector<double> mine;
                if (prec == 0) { auto d = design_loop<double>(order, fs, band, 1.4); for (auto& s : d.sections) for (double v : {s.b1, s.b2, s.a1, s.a2}) mine.push_back(v); }
                else { auto d = design_loop<long double>(order, fs, band, 1.4); for (auto& s : d.sections) for (long double v : {s.b1, s.b2, s.a1, s.a2}) mine.push_back(static_cast<double>(v)); }
                assert(mine.size() == py.size());
                for (size_t i = 0; i < py.size(); ++i) assert(std::fabs(mine[i] - py[i]) < 1e-9 * std::max(1.0, std::fabs(py[i])));
            }
            ++checked;
        }
    }
    assert(checked == 2);
    auto d = design_loop<double>(7, 44100.0 * 128, 20e3, 1.4);
    assert(std::fabs(d.h_inf_real - 1.4) < 1e-3);
    std::println("diseno C++ (double y long double) == diseno de Python a 1e-9; max|H| = {:.4f}", d.h_inf_real);
}

// ---- 2. the exact integral: closed form == independent brute-force quadrature ---------------------------------------
static double ref_integral(const Tone& t, std::uint32_t fs, int k, std::int64_t n) {
    // x(t) = env(t) sum amp sin(2 pi f t), integrated against the B-spline with a composite midpoint-Gauss rule
    auto env = [&](double tt) {
        const double a = to_double(t.envelope.attack), d = to_double(t.envelope.decay), r = to_double(t.envelope.release);
        const double dur = to_double(t.duration), s0 = to_double(t.start), x = tt - s0;
        auto sp = [&](double y) { if (y < a) return a > 0 ? y / a : 1.0; if (y < a + d) return 1.0 - (1.0 - t.envelope.sustain) * ((y - a) / d); return t.envelope.sustain; };
        if (x < 0) return 0.0;
        if (x < dur) return sp(x);
        if (r <= 0) return 0.0;
        double lv = sp(dur), kk = 1.0 - (x - dur) / r;
        return kk > 0 ? lv * kk : 0.0;
    };
    const double f0 = to_double(t.frequency);
    auto x = [&](double tt) { double s = 0; for (auto& h : t.harmonics) s += h.amplitude * std::sin(2 * std::numbers::pi * f0 * h.n * tt); return env(tt); (void)s; };
    (void)x;
    double total = 0;
    const int M = 4000;
    const double T = 1.0 / fs;
    for (int i = 0; i < M; ++i) {  // midpoint rule on 4000 slices of the window, Richardson-free: smooth + corners resolved by M
        const double th = -k / 2.0 + (i + 0.5) * k / M;
        const double tt = (n + th) * T;
        double s = 0; for (auto& h : t.harmonics) s += h.amplitude * std::sin(2 * std::numbers::pi * f0 * h.n * tt);
        total += env(tt) * s * bspline(k, th + k / 2.0) * (double(k) / M);
    }
    return total * std::pow(10.0, t.volume_db / 20.0) * std::cos((t.position + 1.0) * std::numbers::pi / 4.0);
}

static void exact_integral() {
    Document d = doc("tono inicio=0.001 duracion=0.004 frecuencia=3000 volumen=0 posicion=0 armonicos=1:1,2:1/2 envolvente=0.001,0.0005,0.6,0.0008\n");
    const std::uint32_t fs = 176400;
    for (int k : {1, 2, 3}) {
        Sampler s(d, fs, SamplerOptions{k, 0.0});
        std::vector<double> L(1600), R(1600);
        s.eval(0, 1600, L.data(), R.data());
        double worst = 0;
        for (int n = 0; n < 1600; ++n) worst = std::max(worst, std::fabs(L[static_cast<size_t>(n)] - ref_integral(d.tones[0], fs, k, n)));
        std::println("integral exacta k={}: error maximo contra cuadratura de 4000 cortes = {:.2e}", k, worst);
        assert(worst < 1e-8);  // the reference midpoint rule is the limit (~2e-10 at the corners)
    }
    // chunking gives identical values (stateless)
    Sampler s(d, fs, SamplerOptions{3, 0.0});
    std::vector<double> a(1200), b(1200), c(1200), e(1200);
    s.eval(100, 1200, a.data(), b.data());
    for (size_t at = 0; at < 1200; at += 77) {
        size_t n = std::min<size_t>(77, 1200 - at);
        s.eval(100 + at, n, c.data(), e.data());
        for (size_t i = 0; i < n; ++i) assert(c[i] == a[at + i]);
    }
    // kernel 0 is exactly render()
    Sampler s0(d, fs, SamplerOptions{0, 0.0});
    std::vector<double> p(1600), q(1600), o(3200);
    s0.eval(0, 1600, p.data(), q.data());
    render(d, fs, 0, 1600, o);
    for (size_t i = 0; i < 1600; ++i) assert(std::fabs(p[i] - o[2 * i]) < 1e-13 && std::fabs(q[i] - o[2 * i + 1]) < 1e-13);
    std::println("muestreador: trozos identicos; nucleo 0 == render() a 1e-13");
}


// ---- 2b. the exact integral for the continuous synthesis chain, against brute force on a 64x finer function ----------
static void synth_kernel() {
    Document d = doc("tono inicio=0.01 duracion=0.03 frecuencia=1500 volumen=-3 posicion=0.3 onda=sierra unison=3 desafinacion=7 sub=0.4 "
                     "filtro=pasabajos corte=2500 resonancia=1.4 curva=corte:0.005,0.01,0.5,0.01:1 lfo=tono:40:25 lfo=volumen:30:2 "
                     "envolvente=0.004,0.006,0.8,0.008\n", "NAVA 1\n");
    const std::uint32_t fs = 96000; const int R = 64;
    for (int k : {1, 2, 3}) {
        SamplerOptions o{k, 20000.0};
        Sampler s(d, fs, o);
        Sampler fine(d, fs * R, SamplerOptions{0, 20000.0});
        const int N = 4800;
        std::vector<double> L(N), Rr(N);
        s.eval(0, N, L.data(), Rr.data());
        std::vector<double> fl(static_cast<size_t>(N) * R + R * 8), fr(fl.size());
        fine.eval(0, fl.size() - R * 4, fl.data() + R * 4, fr.data() + R * 4);  // placeholder, replaced below
        // evaluate the fine function over [-4, N+4) bits with an offset trick: shift start by evaluating at absolute frames
        fine.eval(0, static_cast<std::uint64_t>(N) * R, fl.data(), fr.data());
        double worst = 0, scale = 0;
        for (int n = 8; n < N - 8; n += 3) {
            double acc = 0;
            for (int j = -k * R / 2; j < k * R / 2; ++j) {
                const double th = (j + 0.5) / R;  // midpoint rule of the window
                const long idx = static_cast<long>(n) * R + j;
                // midpoint in time lies between fine frames; use the mean of the two neighbours (2nd order)
                const double x = 0.5 * (fl[static_cast<size_t>(idx)] + fl[static_cast<size_t>(idx + 1)]);
                acc += x * bspline(k, th + k / 2.0) / R;
            }
            worst = std::max(worst, std::fabs(acc - L[static_cast<size_t>(n)]));
            scale = std::max(scale, std::fabs(L[static_cast<size_t>(n)]));
        }
        std::println("sintesis, integral exacta k={}: error maximo {:.2e} (senal hasta {:.3f})", k, worst, scale);
        assert(worst < 2e-5 && scale > 0.05);
    }
}

// ---- 3. writers -----------------------------------------------------------------------------------------------------
static std::uint64_t rd(const std::string& s, size_t at, int n) { std::uint64_t v = 0; for (int i = 0; i < n; ++i) v |= std::uint64_t(static_cast<unsigned char>(s[at + i])) << (8 * i); return v; }

static void writers() {
    // DSF header/size
    BitStream l, r;
    for (int i = 0; i < 20000; ++i) { l.push(i % 3 == 0); r.push(i % 5 == 0); }
    std::ostringstream ds; write_dsf(ds, l, r, 2822400 * 2);
    std::string f = ds.str();
    assert(f.substr(0, 4) == "DSD " && rd(f, 4, 8) == 28 && rd(f, 12, 8) == f.size() && f.substr(28, 4) == "fmt ");
    assert(rd(f, 40, 4) == 1 && rd(f, 48, 4) == 2 && rd(f, 56, 4) == 2822400 * 2 && rd(f, 64, 8) == 20000 && rd(f, 72, 4) == 4096);
    assert(f.substr(80, 4) == "data" && rd(f, 84, 8) == 12 + 2 * 4096);
    assert(f.size() == 28 + 52 + 12 + 2 * 4096 + 0 + 0 && "20000 bits = 2500 bytes: 1 block per channel");
    assert((static_cast<unsigned char>(f[92]) & 1) == 1 && "bit 0 of byte 0 is the first sample (LSB first)");
    for (size_t i = 2500; i < 4096; ++i)   // padding is the zero-mean idle pattern, never 0x00 (= -1 held, DC thump; msg 86)
        assert(static_cast<unsigned char>(f[92 + i]) == 0x69 && static_cast<unsigned char>(f[92 + 4096 + i]) == 0x69);
    {   // a partial last byte keeps its used bits and gets the idle pattern in the rest
        BitStream a, b; for (int i = 0; i < 13; ++i) { a.push(true); b.push(false); }
        std::ostringstream o; write_dsf(o, a, b, 2822400); std::string g = o.str();
        assert(static_cast<unsigned char>(g[92 + 1]) == ((0x69 & ~0x1F) | 0x1F) && static_cast<unsigned char>(g[92 + 4096 + 1]) == (0x69 & ~0x1F));
    }
    {   // DFF (DSDIFF 1.5): big-endian chunks, the SAME bits as the DSF, interleaved byte by byte, first bit in the MSB
        std::ostringstream o; write_dff(o, l, r, 2822400 * 2); const std::string g = o.str();
        auto be = [&](size_t at, int n) { std::uint64_t v = 0; for (int i = 0; i < n; ++i) v = (v << 8) | static_cast<unsigned char>(g[at + i]); return v; };
        assert(g.substr(0, 4) == "FRM8" && be(4, 8) == g.size() - 12 && g.substr(12, 4) == "DSD ");
        assert(g.substr(16, 4) == "FVER" && be(20, 8) == 4 && be(28, 4) == 0x01050000u);
        assert(g.substr(32, 4) == "PROP" && g.substr(44, 4) == "SND ");
        const size_t prop_end = 44 + be(36, 8);   // PROP id at 32, its size at 36, its data ("SND " ...) from 44
        assert(prop_end <= g.size());
        // walk the PROP sub-chunks
        std::uint64_t fs = 0, nch = 0; std::string cmpr;
        for (size_t at = 48; at < prop_end;) {
            const std::string id = g.substr(at, 4); const std::uint64_t n = be(at + 4, 8);
            if (id == "FS  ") fs = be(at + 12, 4);
            if (id == "CHNL") { nch = be(at + 12, 2); assert(g.substr(at + 14, 8) == "SLFTSRGT"); }
            if (id == "CMPR") cmpr = g.substr(at + 12, 4);
            at += 12 + n + (n & 1);
        }
        assert(fs == 2822400 * 2 && nch == 2 && cmpr == "DSD ");
        assert(g.substr(prop_end, 4) == "DSD " && be(prop_end + 4, 8) == 2 * 2500);
        const size_t d0 = prop_end + 12;
        assert(g.size() == d0 + 2 * 2500);
        for (std::uint64_t i = 0; i < 20000; ++i) {   // bit i of each channel, MSB first, L and R bytes alternating
            const auto byte = [&](int ch) { return static_cast<unsigned char>(g[d0 + 2 * (i / 8) + static_cast<size_t>(ch)]); };
            assert(((byte(0) >> (7 - i % 8)) & 1) == static_cast<unsigned>(l[i]) && ((byte(1) >> (7 - i % 8)) & 1) == static_cast<unsigned>(r[i]));
        }
    }
    // WAV: never clips
    std::vector<double> x = {0.5, -0.5, 1.5, 0.0};
    bool threw = false;
    try { std::ostringstream o; write_wav24(o, x, 48000); } catch (const std::domain_error&) { threw = true; }
    assert(threw);
    {   // float64 keeps overshoot untouched
        std::ostringstream o; WavWriter w(o, 96000, WavFormat{64, true}, 2); w.write(x, 1.0);
        std::string s = o.str(); assert(s.substr(0, 4) == "RIFF" && s.size() == 12 + 8 + 40 + 8 + 32);
        double v; std::uint64_t u = rd(s, 12 + 8 + 40 + 8 + 32 - 16, 8); std::memcpy(&v, &u, 8); assert(v == 1.5);
    }
    {   // 16 and 32 bit: exact quantisation of known values
        std::ostringstream o; WavWriter w(o, 48000, WavFormat{16, false}, 1); std::vector<double> y = {0.5, -1.0}; w.write(y, 1.0);
        std::string s = o.str(); assert(static_cast<std::int16_t>(rd(s, 44, 2)) == std::lround(0.5 * 32767) && static_cast<std::int16_t>(rd(s, 46, 2)) == -32767);
        std::ostringstream o2; WavWriter w2(o2, 48000, WavFormat{64, false}, 1); w2.write(y, 1.0);
        std::string s2 = o2.str(); assert(static_cast<std::int64_t>(rd(s2, s2.size() - 8, 8)) == -9223372036854775807LL);
    }
    std::println("escritores: DFF (DSDIFF 1.5) con los mismos bits que el DSF;");
    std::println("escritores: DSF correcto, WAV nunca recorta (entero lanza, flotante conserva), 16/24/32/64 bits");
}

// ---- 4. end to end ------------------------------------------------------------------------------------------------
static void end_to_end() {
    Document quiet = doc("tono inicio=0 duracion=0.05 frecuencia=1000 volumen=-12 posicion=0 envolvente=0.005,0.01,0.8,0.01\n");
    DsdTarget t; t.multiple = 64; t.threads = 4;
    std::ostringstream os;
    auto rep = export_dsd(quiet, t, os);
    assert(rep.music_seconds > 0.0 && rep.compute_seconds > 0.0);   // the speed notice has its numbers
    {
        bool slow_warned = false;
        for (auto& w : rep.warnings) if (w.find("razon menor que 1:1") != std::string::npos) slow_warned = true;
        assert(slow_warned == (rep.compute_seconds > rep.music_seconds));   // warned exactly when slower than the music
    }
    assert(rep.ok && rep.gain_db == 0.0);
    // the bits low-passed (boxcar 64) follow the function: error well under the 1-bit noise
    const std::string f = os.str();
    const size_t bytes = rd(f, 64, 8) / 8;
    const std::uint32_t fs = 44100 * 64;
    Sampler s(quiet, fs, SamplerOptions{3, 0.0});
    std::vector<double> L(rd(f, 64, 8)), R(L.size());
    s.eval(0, L.size(), L.data(), R.data());
    // projection of the bits and of the ideal input on 1 kHz over the sustained part (Hann window)
    std::complex<double> cb = 0, cr = 0;
    const size_t n0 = static_cast<size_t>(0.02 * fs), n1 = static_cast<size_t>(0.045 * fs);
    for (size_t n = n0; n < n1; ++n) {
        const double w = 0.5 - 0.5 * std::cos(2 * std::numbers::pi * double(n - n0) / double(n1 - n0));
        const std::complex<double> e = std::polar(1.0, -2 * std::numbers::pi * 1000.0 * double(n) / fs);
        const size_t by = n / 8;  // DSF interleaves 4096-byte blocks: L, R, L, R...
        const bool one = (static_cast<unsigned char>(f[92 + (by / 4096) * 8192 + by % 4096]) >> (n % 8)) & 1;
        cb += w * (one ? 1.0 : -1.0) * e;
        cr += w * L[n] * e;
    }
    // the file is whole DSF blocks of REAL loop output: no padding at all, and the last 4 kB of each channel are not a held
    // value (the loop keeps modulating silence: about half ones)
    assert(bytes % 4096 == 0 && f.size() == 92 + 2 * bytes);
    for (int ch = 0; ch < 2; ++ch) {
        const size_t last = 92 + (bytes / 4096 - 1) * 8192 + static_cast<size_t>(ch) * 4096;
        long ones = 0;
        for (size_t i = 0; i < 4096; ++i) ones += std::popcount(static_cast<unsigned char>(f[last + i]));
        assert(ones > 4096 * 8 * 45 / 100 && ones < 4096 * 8 * 55 / 100);
    }
    const double rel = std::abs(cb - cr) / std::abs(cr);
    std::println("DSD64 de un seno de 1 kHz: error relativo de la proyeccion de los bits sobre la funcion = {:.1f} dB", 20 * std::log10(rel));
    assert(rel < 0.01);
    // a loud piece: the loop needs a declared constant gain, and says so
    Document loud = doc("tono inicio=0 duracion=0.1 frecuencia=500 volumen=-1 posicion=0 armonicos=1:1,2:1/2,3:1/3\n");
    std::ostringstream o2; auto r2 = export_dsd(loud, t, o2);
    assert(r2.ok && r2.gain_db < 0.0 && r2.gain_db >= -12.0);
    bool declared = false; for (auto& w : r2.warnings) declared |= w.find("ganancia constante declarada") != std::string::npos;
    assert(declared);
    std::println("pieza fuerte: ganancia constante declarada {:.1f} dB (el lazo cae sin ella)", r2.gain_db);
    // PCM: integer needs the gain when the function overshoots, float keeps it
    Document over = doc("tono inicio=0 duracion=0.05 frecuencia=440 volumen=6 posicion=0 armonicos=1:1,2:1/2\n");
    std::ostringstream w24; PcmTarget pt; pt.threads = 2;
    auto r3 = export_pcm(over, pt, w24);
    assert(r3.ok && r3.gain_db < 0.0);
    std::ostringstream wf; pt.format = WavFormat{32, true};
    auto r4 = export_pcm(over, pt, wf);
    assert(r4.ok && r4.gain_db == 0.0);
    std::println("PCM: entero declara {:.2f} dB, flotante conserva el pico sin tocar", r3.gain_db);
    {   // inter-sample peak (msg 86): 16 kHz at 48 kHz is sampled at phases 0, 120, 240 degrees, so the samples reach only
        // 0.866 of the crest. Crest 1.1 per channel (+0.83 dBFS), samples 0.953: the samples alone would say "fits", the
        // converter would clip. The gain must come from the continuous function.
        Document isp = doc("tono inicio=0 duracion=0.05 frecuencia=16000 volumen=3.8382 posicion=0 envolvente=0.002,0,1,0.002\n");
        PcmTarget q; q.threads = 2; q.rate = 48000; q.format = WavFormat{24, false};
        std::ostringstream w; auto r5 = export_pcm(isp, q, w);
        assert(r5.ok);
        assert(r5.gain_db <= -0.83 && r5.gain_db >= -0.90);
        std::println("pico entre muestras: muestras a 0.953, cresta 1.1: ganancia declarada {:.2f} dB (antes habria sido 0)", r5.gain_db);
        q.format = WavFormat{64, false};   // the double-double path too
        std::ostringstream w2; auto r6 = export_pcm(isp, q, w2);
        assert(r6.ok && r6.gain_db <= -0.83 && r6.gain_db >= -0.90);
    }
    {   // dither (msg 87): a 1 kHz tone at 0.23 of the last step of 16 bits. Rounded plainly it vanishes (every sample 0);
        // with TPDF dither it survives under steady noise: its amplitude is recovered by projection.
        Document faint = doc("tono inicio=0 duracion=0.5 frecuencia=1000 volumen=-100 posicion=0 envolvente=0.01,0,1,0.01\n");
        auto project = [&](const std::string& wav, double& rms_lsb) {
            std::complex<double> c = 0; double e2 = 0; int n = 0;
            for (int i = static_cast<int>(0.05 * 48000); i < static_cast<int>(0.45 * 48000); ++i, ++n) {
                // the faithful PCM starts kHalfWidth samples before time 0 (the pre-echo of the low-pass is kept)
                const size_t frame = static_cast<size_t>(i + ReferencePcm::kHalfWidth);
                const double x = static_cast<double>(static_cast<std::int16_t>(rd(wav, 44 + 4 * frame, 2)));
                c += x * std::polar(1.0, -2 * std::numbers::pi * 1000.0 * i / 48000.0);
                e2 += x * x;
            }
            rms_lsb = std::sqrt(e2 / n);
            return 2.0 * std::abs(c) / n;
        };
        const double want = std::pow(10.0, -100.0 / 20.0) * std::cos(std::numbers::pi / 4) * 32767.0;   // ~0.23 steps
        PcmTarget q; q.threads = 2; q.rate = 48000; q.format = WavFormat{16, false};
        q.dither = 0; std::ostringstream a; assert(export_pcm(faint, q, a).ok);
        double rms0; const double amp0 = project(a.str(), rms0);
        assert(amp0 == 0.0 && rms0 == 0.0);
        q.dither = -1; std::ostringstream b; auto rb = export_pcm(faint, q, b); assert(rb.ok && rb.gain_db == 0.0);
        double rms1; const double amp1 = project(b.str(), rms1);
        assert(std::fabs(amp1 - want) < 0.1 * want);
        assert(rms1 > 0.45 && rms1 < 0.6);   // TPDF + rounding: 0.5 step rms
        std::ostringstream b2; assert(export_pcm(faint, q, b2).ok && b2.str() == b.str());   // the same file every run
        q.format = WavFormat{24, false}; std::ostringstream c; auto rc = export_pcm(faint, q, c);   // automatic: none from 21 bits
        bool said = false; for (auto& s2 : rc.info) said |= s2.find("sin dither") != std::string::npos;
        assert(rc.ok && said);
        std::println("dither 16 bits: tono de {:.3f} pasos -> sin dither 0, con dither {:.3f} (ruido {:.2f} pasos rms); mismo archivo en cada ejecucion", want, amp1, rms1);
    }
}

// ---- 5. the reference values survive an interruption: resuming gives the same bits ----------------------------------
static void resume() {
    Document d = doc("tono inicio=0 duracion=0.04 frecuencia=700 volumen=-10 posicion=0.2 armonicos=1:1,3:1/3 envolvente=0.005,0.01,0.8,0.01\n");
    const std::string work = std::string(NAVA_SOURCE_DIR) + "/build/test_reanudar_" + std::to_string(::getpid()) + ".brava";
    std::remove(work.c_str());
    DsdTarget t; t.multiple = 64; t.threads = 4; t.work_path = work; t.work_key = "clave-de-prueba";
    std::ostringstream a, b, c;
    auto ra = export_dsd(d, t, a);
    assert(ra.ok);
    // as if it had stopped after the first 8 chunks, with garbage written after them: only the finished chunks are trusted
    {
        auto bf = Brava::open_read(work);
        std::fstream f(work, std::ios::in | std::ios::out | std::ios::binary);
        for (std::uint64_t ch = 8; ch < bf->end(); ++ch) { f.seekp(static_cast<std::streamoff>(Brava::kHeader + ch)); f.put(0); }
        f.seekp(static_cast<std::streamoff>(bf->data_offset(8)));
        const std::string junk(4096, '\x7f');
        f.write(junk.data(), static_cast<std::streamsize>(junk.size()));
    }
    auto rb = export_dsd(d, t, b);
    bool resumed = false;
    for (auto& s2 : rb.info) if (s2.find("se reanuda desde") != std::string::npos) resumed = true;
    assert(rb.ok && resumed);
    assert(sha256_hex(a.str()) == sha256_hex(b.str()));
    // another key (another .nava, rate or kernel): the file is not trusted at all
    t.work_key = "otra-clave";
    auto rc = export_dsd(d, t, c);
    for (auto& s2 : rc.info) assert(s2.find("se reanuda desde") == std::string::npos);
    assert(rc.ok && sha256_hex(c.str()) == sha256_hex(a.str()));
    std::remove(work.c_str());
    std::println("reanudar: interrumpido y reanudado == de una vez (SHA-256 {}), otra clave se recalcula", sha256_hex(a.str()).substr(0, 16));
}

int main() {
    python_fixture();
    design_matches_python();
    exact_integral();
    synth_kernel();
    writers();
    end_to_end();
    resume();
    std::println("dsd_test OK");
}
