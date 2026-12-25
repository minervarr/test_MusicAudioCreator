#undef NDEBUG
#include <cassert>
#include <cmath>
#include <print>
#include <string>
#include <vector>
#include "nava/parser.hh"
#include "nava/render.hh"
using namespace nava;

static Document doc(const std::string& body, const char* head = "NAVA 1\n") {
    auto d = parse(std::string(head) + body);
    if (!d) { std::println("parse error {}:{} {}", d.error().line, d.error().column, d.error().message); std::abort(); }
    return *d;
}
static std::vector<double> run(const Document& d, unsigned fs, std::uint64_t first, std::uint64_t n) {
    std::vector<double> out(2 * n);
    render(d, fs, first, n, out);
    return out;
}
static double rms(const std::vector<double>& v) { double s = 0; for (double x : v) s += x * x; return std::sqrt(s / v.size()); }
static bool fails(const std::string& text) { return !parse(text).has_value(); }

int main() {
    const unsigned fs = 48000;
    // 1. errors: synthesis keys need NAVA 1 and 'onda'
    assert(fails("NAVA 0\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 filtro=pasabajos\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=raro\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra unison=99\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra lfo=nada:5:1\n"));
    assert(fails("NAVA 2\n"));
    assert(parse("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440\n").has_value());

    // 2. a NAVA 1 tone without 'onda' sounds exactly like the same tone in NAVA 0
    {
        auto a = run(doc("tono inicio=0 duracion=1 frecuencia=440 armonicos=1:1,2:1/2\n"), fs, 100, 500);
        auto b = run(doc("tono inicio=0 duracion=1 frecuencia=440 armonicos=1:1,2:1/2\n", "NAVA 0\n"), fs, 100, 500);
        assert(a == b);
    }
    // 3. msg 69: erradicated blocks are rejected at parse time, with an explicit reason
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra distorsion=10:suave\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra distorsion=10:dura\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=ruido\n"));
    assert(fails("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra lfo=drive:1:3\n"));
    {
        auto e = parse("NAVA 1\ntono inicio=0 duracion=1 frecuencia=440 onda=sierra distorsion=10\n");
        assert(!e && e.error().message.find("ERRADICADA") != std::string::npos);
    }
    // 4. a synthesis tone SOUNDS now (continuous blocks, phase 3); no warning, deterministic, and the old additive tone is untouched
    {
        Document d = doc("tono inicio=0 duracion=1 frecuencia=440 onda=sierra filtro=pasabajos corte=600\n"
                         "tono inicio=0 duracion=1 frecuencia=220 volumen=-6\n");
        std::vector<double> out(2 * 1000);
        auto rep = render(d, fs, 100, 1000, out);
        for (auto& w : rep.warnings) assert(w.find("series de Fourier") != std::string::npos);  // only the honest note about the band cut
        Document only = doc("tono inicio=0 duracion=1 frecuencia=440 onda=sierra\n");
        auto o = run(only, fs, 100, 1000), o2 = run(only, fs, 100, 1000);
        assert(rms(o) > 0.01 && o == o2);
    }
    // 5. GUARDIAN (msg 69): the master is a function; two export rates are samples of the SAME function.
    //    Frame n at 48 kHz and frame 2n at 96 kHz are the same instant: the values must agree.
    {
        Document d = doc("tono inicio=1/7 duracion=1 frecuencia=440 volumen=-6 posicion=0.3 armonicos=1:1,2:1/2,3:1/3 envolvente=1/20,1/10,0.7,1/10\n");
        auto a = run(d, 48000, 14400, 2000), b = run(d, 96000, 28800, 4000);
        assert(rms(a) > 0.01);  // the compared instants really sound
        double worst = 0;
        for (size_t n = 0; n < 2000; ++n)
            for (int c = 0; c < 2; ++c) worst = std::max(worst, std::fabs(a[2 * n + c] - b[2 * (2 * n) + c]));
        std::println("independencia de la tasa: diferencia maxima {}", worst);
        assert(worst < 1e-12);
    }
    // 6. A1: the band is the export's, not the function's. A tone with a harmonic at 30 kHz, exported at 96 kHz with
    //    band 24 kHz, equals the 48 kHz export (which cuts at its own Nyquist); with a 48 kHz band it keeps the harmonic.
    {
        Document d = doc("tono inicio=0 duracion=1 frecuencia=10000 volumen=-6 armonicos=1:1,3:1/2\n");
        std::vector<double> a(2 * 1000), b(2 * 2000), c(2 * 2000);
        auto ra = render(d, 48000, 100, 1000, a);
        auto rb = render(d, 96000, 200, 2000, b, RenderOptions{24000.0});
        render(d, 96000, 200, 2000, c, RenderOptions{48000.0});
        assert(!ra.warnings.empty() && !rb.warnings.empty());
        double w1 = 0, w2 = 0;
        for (size_t n = 0; n < 1000; ++n) {
            w1 = std::max(w1, std::fabs(a[2 * n] - b[2 * (2 * n)]));
            w2 = std::max(w2, std::fabs(a[2 * n] - c[2 * (2 * n)]));
        }
        std::println("banda: mismo corte {} ; con el armonico {}", w1, w2);
        assert(w1 < 1e-12 && w2 > 0.05);
    }

    // 7. Fourier series are the COMPLETE definitions: with a huge band they approach the textbook waveforms
    {
        const double f0 = 10.0;  // band 400 kHz -> 40000 harmonics
        auto at = [&](const char* wave, double p, const char* extra_) {
            Document d = doc(std::string("tono inicio=0 duracion=1000 frecuencia=10 volumen=0 posicion=0 onda=") + wave + extra_ + "\n");
            std::vector<double> o(2);
            const double t = p / f0;                       // seconds of phase p
            const std::uint64_t n = static_cast<std::uint64_t>(std::llround(t * 800000.0));
            render(d, 800000, n, 1, o, RenderOptions{400000.0});
            return o[0] / std::cos(3.14159265358979323846 / 4);
        };
        for (double p : {0.1, 0.2, 0.7, 0.9}) {
            assert(std::fabs(at("sierra", p, "") - (2 * p - 1)) < 2e-4);
            assert(std::fabs(at("triangular", p, "") - (4 * std::fabs(p - 0.5) - 1)) < 1e-8);
            assert(std::fabs(at("cuadrada", p, " ancho=0.3") - (p < 0.3 ? 1.0 : -1.0)) < 2e-4);
        }
        std::println("series de Fourier completas: sierra, triangular, cuadrada = la forma de libro");
    }
    // 8. pitch modulation: the phase is the EXACT integral of the instantaneous frequency (independent Simpson reference)
    {
        Document d = doc("tono inicio=0 duracion=2 frecuencia=300 volumen=0 posicion=0 onda=senoidal lfo=tono:5:30\n");
        std::vector<double> o(2 * 4000);
        render(d, 96000, 1000, 4000, o);
        const double g = std::cos(3.14159265358979323846 / 4);
        double worst = 0;
        for (int n = 0; n < 4000; n += 53) {
            const double t = (1000.0 + n) / 96000.0;
            // phase = 300 * integral_0^t 2^(30 sin(2 pi 5 s)/1200) ds, Simpson with 200000 slices
            const int M = 200000; const double h = t / M; double sum = 0;
            for (int i = 0; i <= M; ++i) {
                const double w = i == 0 || i == M ? 1 : (i & 1 ? 4 : 2);
                sum += w * std::exp2(30.0 * std::sin(2 * 3.14159265358979323846 * 5 * i * h) / 1200.0);
            }
            const double phase = 300.0 * sum * h / 3.0;
            worst = std::max(worst, std::fabs(o[2 * n] - g * std::sin(2 * 3.14159265358979323846 * phase)));
        }
        std::println("vibrato: error maximo contra la integral exacta de la frecuencia = {:.2e}", worst);
        assert(worst < 1e-9);
    }
    // 9. filter = the exact second-order response at the harmonic: at the cutoff a low-pass gives |H| = Q, phase -90 deg
    {
        Document d = doc("tono inicio=0 duracion=5 frecuencia=1000 volumen=0 posicion=0 onda=senoidal filtro=pasabajos corte=1000 resonancia=2\n");
        std::vector<double> o(2 * 960);
        render(d, 96000, 4800, 960, o);
        const double g = std::cos(3.14159265358979323846 / 4);
        for (int n = 0; n < 960; n += 17) {
            const double th = 2 * 3.14159265358979323846 * 1000.0 * (4800.0 + n) / 96000.0;
            assert(std::fabs(o[2 * n] - g * 2.0 * std::sin(th - 3.14159265358979323846 / 2)) < 1e-12);
        }
        std::println("filtro: en el corte |H| = Q = 2 y fase -90 grados, exacto a 1e-12");
    }
    // 10. GUARDIAN for synthesis: every block (unison, sub, vibrato, filter sweep, curve) gives the same function at two rates
    {
        Document d = doc("tono inicio=1/7 duracion=1 frecuencia=220 volumen=-6 posicion=0.2 onda=sierra unison=4 desafinacion=9 sub=0.5 "
                         "filtro=pasabajos corte=900 resonancia=1.5 curva=corte:1/6,2/5,0.5,1/3:1.2 lfo=tono:5:9 lfo=volumen:3:2:triangular "
                         "lfo=posicion:2:0.3 envolvente=1/12,1/8,0.85,1/3\n");
        auto a = run(d, 48000, 14400, 3000), b = run(d, 96000, 28800, 6000);
        assert(rms(a) > 0.01);
        double w = 0;
        for (size_t n = 0; n < 3000; ++n) for (int c = 0; c < 2; ++c) w = std::max(w, std::fabs(a[2 * n + c] - b[2 * (2 * n) + c]));
        std::println("sintesis, independencia de la tasa (sin banda comun): diferencia maxima {:.3e}", w);
        // with the SAME band the two exports are samples of one function: bit-identical instants
        std::vector<double> x(2 * 3000), y(2 * 6000);
        render(d, 48000, 14400, 3000, x, RenderOptions{20000.0});
        render(d, 96000, 28800, 6000, y, RenderOptions{20000.0});
        double w2 = 0;
        for (size_t n = 0; n < 3000; ++n) for (int c = 0; c < 2; ++c) w2 = std::max(w2, std::fabs(x[2 * n + c] - y[2 * (2 * n) + c]));
        std::println("sintesis, misma banda: diferencia maxima {:.3e}", w2);
        assert(w2 < 1e-12);
    }
    std::println("synth ok");
}
