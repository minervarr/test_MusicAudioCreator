// Medida: tamano de los saltos que deja el corte de banda abrupto en la sintesis de un .nava (revision del mensaje 86).
// Compilar (desde la raiz, con la version release ya construida):
//   c++ -std=c++23 -O2 -Iinclude -Isrc tools/medidas/saltos_de_banda.cc build/linux_release/libnava.a -lpthread -o build/saltos
//   build/saltos examples/lacrimosa/v3-continua.nava
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include "nava/parser.hh"
#include "../src/synthesis.hh"
#include "../src/detail.hh"
using namespace nava;
int main(int argc, char** argv) {
    std::ifstream in(argv[1]); std::stringstream ss; ss << in.rdbuf();
    auto doc = parse(ss.str());
    if (!doc) { std::printf("parse error\n"); return 1; }
    for (double band : {24000.0, 50000.0, 96000.0}) {
        double worst = 0, worst_t = 0; int ncross = 0; int tonew = -1;
        std::vector<double> js;
        for (size_t ti = 0; ti < doc->tones.size(); ++ti) {
            const Tone& t = doc->tones[ti];
            if (!t.synth.active) continue;
            const double dur = nava::to_double(t.duration);
            detail::SynthTone st(t, dur);
            for (auto [a, b] : st.band_steps(band)) {
                const double tm = 0.5 * (a + b);
                const double env = detail::envelope_level(t.envelope, tm, dur);
                if (env == 0) continue;
                const double e = env * st.gain(tm);
                double gl, gr; st.pan(tm, gl, gr);
                const double g = std::max(gl, gr);
                double amp = 0;
                for (double dq : {0.0, 0.25 / band, 0.5 / band, 0.75 / band}) {
                    const double d = st.osc(tm + dq, band * 1.002, 0, 0, e, 0) - st.osc(tm + dq, band * 0.998, 0, 0, e, 0);
                    amp = std::max(amp, std::fabs(d) * g);
                }
                ++ncross; js.push_back(amp);
                if (amp > worst) { worst = amp; worst_t = nava::to_double(t.start) + tm; tonew = static_cast<int>(ti) + 1; }
            }
        }
        std::sort(js.begin(), js.end());
        const double med = js.empty() ? 0 : js[js.size() / 2];
        std::printf("banda %6.0f Hz: %d cruces; salto mayor %.3e (%.1f dBFS) en tono %d, t=%.3f s; mediana %.3e (%.1f dBFS)\n",
                    band, ncross, worst, 20 * std::log10(worst + 1e-300), tonew, worst_t, med, 20 * std::log10(med + 1e-300));
    }
}
