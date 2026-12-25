// Stage C of docs/24: a coordinator and three helpers on this computer (one of them delivers FALSE copies whose own SHA-256 is
// consistent). Every part is accepted only with two identical copies from different helpers, plus a spot check; the audio made
// from the accepted parts is identical (SHA-256) to the direct export. And the spot check alone catches a false chunk.
#undef NDEBUG
#include <atomic>
#include <cassert>
#include <unistd.h>
#include <chrono>
#include <filesystem>
#include <print>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "nava/brava.hh"
#include "nava/comunidad.hh"
#include "nava/export.hh"
#include "nava/parser.hh"
#include "nava/sha256.hh"

using namespace nava;

int main() {
    const std::string text = "NAVA 0\ntono inicio=0 duracion=0.02 frecuencia=700 volumen=-10 posicion=0.2 armonicos=1:1,3:1/3 envolvente=0.003,0.005,0.8,0.005\n";
    const Document doc = *parse(text);
    const std::string D = std::string(NAVA_SOURCE_DIR) + "/build/test_comunidad_" + std::to_string(::getpid());   // own per process
    std::filesystem::remove_all(D);
    std::filesystem::create_directories(D);
    auto quiet = [](const std::string&) {};
    auto loud = [](const std::string& s) { std::println("  {}", s); };

    CoordinatorOptions co;
    co.nava_text = text;
    co.base = D + "/pieza";
    co.outputs = {CommunityOutput{true, 64, 0}, CommunityOutput{false, 0, 48000}};
    co.parts = 3;
    co.copies = 2;
    co.spot_check = 0.25;
    co.threads = 4;
    co.bind = "127.0.0.1";
    co.port = 0;
    co.linger_seconds = 1.0;
    std::atomic<int> port{0};
    co.on_listen = [&](std::uint16_t p) { port = p; };
    CoordinatorResult res;
    std::thread coord([&] { res = coordinate(co, loud); });
    while (port == 0) std::this_thread::sleep_for(std::chrono::milliseconds(20));

    std::vector<std::thread> helpers;
    std::vector<int> rc(3, -1);
    for (int h = 0; h < 3; ++h)
        helpers.emplace_back([&, h] {
            HelperOptions ho;
            ho.port = static_cast<std::uint16_t>(port.load());
            ho.name = h == 2 ? "tramposo" : "ayudante" + std::to_string(h);
            ho.threads = 4;
            ho.workdir = D + "/" + ho.name;
            ho.retry_seconds = 0.2;
            ho.max_retries = 10;
            ho.corrupt_for_test = h == 2;
            rc[static_cast<std::size_t>(h)] = help_coordinator(ho, quiet);
        });
    for (auto& t : helpers) t.join();
    coord.join();
    assert(res.ok);
    assert(res.files.size() == 6);
    std::println("coordinador: 6 partes aceptadas (2 copias identicas cada una; el tramposo nunca entra)");

    // the audio from the accepted parts == the direct export
    std::vector<std::string> dsd_parts, pcm_parts;
    for (auto& f : res.files) (f.find(".dsd64.") != std::string::npos ? dsd_parts : pcm_parts).push_back(f);
    {
        DsdTarget t; t.multiple = 64;
        std::ostringstream direct, joined;
        assert(export_dsd(doc, t, direct).ok);
        t.work_key = dsd_values_key(64, 3, text); t.work_path = D + "/local.dsd64.brava"; t.inputs = dsd_parts;
        auto r = export_dsd(doc, t, joined);
        assert(r.ok && sha256_hex(joined.str()) == sha256_hex(direct.str()));
        std::println("DSD64 desde las partes de la comunidad == directo (SHA-256 {})", sha256_hex(direct.str()).substr(0, 16));
    }
    {
        PcmTarget t; t.rate = 48000; t.format = WavFormat{24, false};
        std::ostringstream direct, joined;
        assert(export_pcm(doc, t, direct).ok);
        t.work_key = pcm_values_key(48000, text); t.work_path = D + "/local.pcm-48000.brava"; t.inputs = pcm_parts;
        auto r = export_pcm(doc, t, joined);
        assert(r.ok && sha256_hex(joined.str()) == sha256_hex(direct.str()));
        std::println("PCM 24 bits 48 kHz desde las partes de la comunidad == directo");
    }
    // the spot check alone catches a false chunk
    {
        const std::string f = dsd_parts[1], bad = D + "/falsa.brava";
        std::filesystem::copy_file(f, bad);
        auto b0 = Brava::open_read(bad);
        std::string what;
        auto b = Brava::create_or_resume(bad, b0->id(), b0->first(), b0->end(), true, what);
        const std::uint64_t c = b->first() + 2, n = b->chunk_values(c);
        std::vector<double> l(n), r(n);
        double* cols[2] = {l.data(), r.data()};
        b->get_cols(c, cols);
        r[7] += 1e-13;
        const double* cc[2] = {l.data(), r.data()};
        b->put_cols(c, cc);
        b->mark_done({c});
        b.reset();
        auto g = Brava::open_read(f), x = Brava::open_read(bad);
        const SpotCheck ok = brava_spot_check(doc, *g, 1.0, 1, 4, 1, quiet);
        const SpotCheck ko = brava_spot_check(doc, *x, 1.0, 1, 4, 1, quiet);
        assert(ok.checked == g->done_count() && ok.wrong.empty());
        assert(ko.wrong.size() == 1 && ko.wrong[0] == c);
        std::println("verificacion: {} trozos recalculados aqui, iguales; en la copia falsa encuentra el trozo {}", ok.checked, c);
    }
    std::filesystem::remove_all(D);
    std::println("comunidad_test OK");
}
