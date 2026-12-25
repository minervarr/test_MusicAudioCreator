// The .brava files (docs/24, msgs 101-102): computing in parts, on one or many computers, and joining gives the SAME BITS as computing
// everything at once; a damaged, altered or foreign file is refused and named; the .trabajo of the earlier program is imported bit for bit.
#undef NDEBUG
#include <cassert>
#include <unistd.h>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <print>
#include <sstream>
#include <string>
#include <vector>

#include "nava/brava.hh"
#include "nava/export.hh"
#include "nava/parser.hh"
#include "nava/sha256.hh"

using namespace nava;

static Document doc(const char* body) {
    auto d = parse(std::string("NAVA 0\n") + body);
    if (!d) { std::println("parse error {}:{} {}", d.error().line, d.error().column, d.error().message); std::abort(); }
    return *d;
}
static std::string dir() {
    const std::string d = std::string(NAVA_SOURCE_DIR) + "/build/test_brava_" + std::to_string(::getpid());   // own per process
    std::filesystem::remove_all(d);
    std::filesystem::create_directories(d);
    return d;
}
static bool has(const ExportReport& r, const char* s) {
    for (auto& i : r.info) if (i.find(s) != std::string::npos) return true;
    return r.error.find(s) != std::string::npos;
}
static void same_chunks(const std::string& part, const std::string& whole) {
    auto p = Brava::open_read(part);
    auto w = Brava::open_read(whole);
    assert(p->id().same_values(w->id()));
    for (std::uint64_t c = p->first(); c < p->end(); ++c) {
        assert(p->done(c) && w->done(c));
        assert(p->stored_sha(c) == w->stored_sha(c));   // equal SHA-256 of the bytes: identical bytes
    }
}
template <class T> static ExportReport run(const Document& d, T t, std::string* out = nullptr) {
    std::ostringstream os;
    ExportReport r;
    if constexpr (std::is_same_v<T, DsdTarget>) r = export_dsd(d, t, os); else r = export_pcm(d, t, os);
    if (out) *out = os.str();
    return r;
}

// ---- 0. parts cover the piece, in order, without overlap ---------------------------------------------------------------------------
static void ranges() {
    for (std::uint64_t chunks : {1ull, 10ull, 11ull, 33ull, 1000ull})
        for (std::uint64_t unit : {1ull, 32ull})
            for (unsigned n : {1u, 2u, 3u, 7u}) {
                std::uint64_t prev = 0;
                for (unsigned k = 1; k <= n; ++k) {
                    std::uint64_t a, b;
                    brava_part_range(chunks, unit, k, n, a, b);
                    assert(a == prev && b >= a && b <= chunks);
                    assert(a % unit == 0 || a == chunks);
                    prev = b;
                }
                assert(prev == chunks);
            }
    std::println("partes k/N: cubren la pieza entera, en orden y sin solaparse");
}

// ---- 1-5. DSD ----------------------------------------------------------------------------------------------------------------------
static void dsd() {
    const Document d = doc("tono inicio=0 duracion=0.02 frecuencia=700 volumen=-10 posicion=0.2 armonicos=1:1,3:1/3 envolvente=0.003,0.005,0.8,0.005\n");
    const std::string D = dir();
    DsdTarget t; t.multiple = 64;
    std::string direct;
    assert(run(d, t, &direct).ok);
    t.work_key = sha256_hex("prueba-brava-dsd");
    // the whole .brava at once, values only (no audio)
    DsdTarget w = t; w.work_path = D + "/entera.dsd64.brava"; w.values_only = true;
    std::string none;
    assert(run(d, w, &none).ok && none.empty());
    // parts 1 and 2 of 3 (the final export computes part 3 itself: "lo que falte lo calcula esta maquina")
    std::vector<std::string> parts;
    for (unsigned k = 1; k <= 2; ++k) {
        DsdTarget p = t; p.work_path = D + "/parte" + std::to_string(k) + ".brava"; p.part = k; p.parts = 3;
        assert(run(d, p).ok);
        parts.push_back(p.work_path);
        same_chunks(p.work_path, w.work_path);
    }
    // part 2 interrupted: its last 3 chunks not finished, garbage written in one of them; repeating the order resumes it
    {
        auto b = Brava::open_read(parts[1]);
        const std::uint64_t a = b->first(), e = b->end();
        assert(e - a >= 4);
        std::fstream f(parts[1], std::ios::in | std::ios::out | std::ios::binary);
        for (std::uint64_t c = e - 3; c < e; ++c) { f.seekp(static_cast<std::streamoff>(Brava::kHeader + (c - a))); f.put(0); }
        f.seekp(static_cast<std::streamoff>(b->data_offset(e - 2)));
        const std::string junk(4096, '\x7f');
        f.write(junk.data(), static_cast<std::streamsize>(junk.size()));
    }
    {
        DsdTarget p = t; p.work_path = parts[1]; p.part = 2; p.parts = 3;
        auto r = run(d, p);
        assert(r.ok && has(r, "se reanuda desde"));
        same_chunks(parts[1], w.work_path);
    }
    // joined: the two parts plus what is missing, computed here = the same DSF as all at once
    DsdTarget j = t; j.work_path = D + "/local.brava"; j.inputs = parts;
    std::string joined;
    auto rj = run(d, j, &joined);
    assert(rj.ok && has(rj, "valores ya calculados"));
    assert(sha256_hex(joined) == sha256_hex(direct));
    // from the whole .brava alone: nothing is computed
    DsdTarget g = t; g.work_path = D + "/local2.brava"; g.inputs = {w.work_path};
    std::string from_whole;
    auto rg = run(d, g, &from_whole);
    assert(rg.ok && has(rg, "todos los valores ya estaban calculados") && sha256_hex(from_whole) == sha256_hex(direct));
    std::println("DSD64: 2 partes + lo que falta (una interrumpida y reanudada) == de una vez == desde el .brava entero (SHA-256 {})",
                 sha256_hex(direct).substr(0, 16));

    // 2. a damaged chunk (bytes changed, its SHA not): refused, the file named
    const std::string bad = D + "/danada.brava";
    std::filesystem::copy_file(parts[0], bad);
    {
        auto b = Brava::open_read(bad);
        std::fstream f(bad, std::ios::in | std::ios::out | std::ios::binary);
        f.seekp(static_cast<std::streamoff>(b->data_offset(b->first()) + 8));
        f.put('\x55');
    }
    DsdTarget x = t; x.work_path = D + "/local3.brava"; x.inputs = {bad};
    auto rx = run(d, x);
    assert(!rx.ok && rx.error.find("danada.brava") != std::string::npos && rx.error.find("SHA-256") != std::string::npos);
    // 3. two files with different values for the same chunk (each one consistent with its own SHA): refused, both named
    const std::string other = D + "/otra.brava";
    std::filesystem::copy_file(parts[0], other);
    {
        auto b0 = Brava::open_read(other);
        std::string what;
        auto b = Brava::create_or_resume(other, b0->id(), b0->first(), b0->end(), false, what);
        assert(what == "se reanuda");
        const std::uint64_t c = b->first(), n = b->chunk_values(c);
        std::vector<double> l(n), r(n);
        double* cols[2] = {l.data(), r.data()};
        b->get_cols(c, cols);
        l[n / 2] += 1e-9;
        const double* cc[2] = {l.data(), r.data()};
        b->put_cols(c, cc);
        b->mark_done({c});
    }
    DsdTarget y = t; y.work_path = D + "/local4.brava"; y.inputs = {parts[0], other};
    auto ry = run(d, y);
    assert(!ry.ok && ry.error.find("DISTINTOS") != std::string::npos && ry.error.find("parte1.brava") != std::string::npos &&
           ry.error.find("otra.brava") != std::string::npos);
    // 4. another piece (another key): refused
    DsdTarget o = t; o.work_key = sha256_hex("otra pieza"); o.work_path = D + "/local5.brava"; o.inputs = {parts[0]};
    auto ro = run(d, o);
    assert(!ro.ok && ro.error.find("no corresponde") != std::string::npos);
    std::println("rechazados y nombrados: un trozo danado, dos archivos con valores distintos, un .brava de otra pieza");

    // 5. a .trabajo of the earlier program (header of 128 bytes, finished-chunk count) is imported bit for bit
    const std::string legacy = D + "/anterior.trabajo";
    {
        auto whole = Brava::open_read(w.work_path);
        const std::uint64_t done = 5, total = whole->id().total, ck = Brava::kChunk;
        char h[128] = {'N', 'A', 'V', 'A', 'U', 'R', 'E', 'F'};
        std::memcpy(h + 8, &total, 8); std::memcpy(h + 16, &ck, 8); std::memcpy(h + 24, &done, 8);
        std::memcpy(h + 32, t.work_key.data(), 64);
        std::ofstream f(legacy, std::ios::binary);
        f.write(h, 128);
        for (std::uint64_t c = 0; c < done; ++c) {
            std::vector<double> all(2 * ck, 0.0);
            double* cols[2] = {all.data(), all.data() + ck};
            whole->get_cols(c, cols);
            f.write(reinterpret_cast<const char*>(all.data()), static_cast<std::streamsize>(all.size() * 8));
        }
    }
    DsdTarget l = t; l.work_path = D + "/local6.brava"; l.legacy_path = legacy;
    std::string imported;
    auto rl = run(d, l, &imported);
    assert(rl.ok && has(rl, "se importaron 5 trozos") && sha256_hex(imported) == sha256_hex(direct));
    assert(!std::filesystem::exists(legacy));
    std::println("un .trabajo anterior: 5 trozos importados bit por bit, mismo DSF");
}

// ---- PCM: one .brava of a rate serves every format at that rate; parts join to the same bits -----------------------------------------
static void pcm() {
    const Document d = doc("tono inicio=0 duracion=0.05 frecuencia=440 volumen=-6 posicion=-0.3 armonicos=1:1,2:1/2 envolvente=0.005,0.01,0.8,0.01\n");
    const std::string D = dir();
    PcmTarget t; t.rate = 48000;
    std::string d24, d16, df32;
    t.format = WavFormat{24, false}; assert(run(d, t, &d24).ok);
    t.format = WavFormat{16, false}; assert(run(d, t, &d16).ok);
    t.format = WavFormat{32, true}; assert(run(d, t, &df32).ok);
    t.work_key = sha256_hex("prueba-brava-pcm");
    PcmTarget w = t; w.work_path = D + "/entera.pcm-48000.brava"; w.values_only = true;
    assert(run(d, w).ok);
    // parts cut on single chunks (the program cuts on superblocks of 32 chunks; any cut must give the same values)
    std::vector<std::string> parts;
    for (unsigned k = 1; k <= 2; ++k) {
        PcmTarget p = t; p.work_path = D + "/parte" + std::to_string(k) + ".brava"; p.part = k; p.parts = 3; p.part_unit = 1;
        assert(run(d, p).ok);
        parts.push_back(p.work_path);
        same_chunks(p.work_path, w.work_path);
    }
    PcmTarget j = t; j.format = WavFormat{24, false}; j.work_path = D + "/local.brava"; j.inputs = parts;
    std::string joined;
    assert(run(d, j, &joined).ok && sha256_hex(joined) == sha256_hex(d24));
    // one .brava, every format of its rate
    const std::pair<WavFormat, const std::string*> fmts[] = {{WavFormat{16, false}, &d16}, {WavFormat{24, false}, &d24}, {WavFormat{32, true}, &df32}};
    int i = 0;
    for (auto& [f, want] : fmts) {
        PcmTarget g = t; g.format = f; g.work_path = D + "/local-f" + std::to_string(i++) + ".brava"; g.inputs = {w.work_path};
        std::string got;
        auto r = run(d, g, &got);
        assert(r.ok && has(r, "ya estaban completos") && sha256_hex(got) == sha256_hex(*want));
    }
    std::println("PCM 48 kHz: 2 partes + lo que falta == de una vez; un solo .brava da 16 bits, 24 bits y f32 identicos a los directos");
}

int main() {
    ranges();
    dsd();
    pcm();
    std::filesystem::remove_all(std::string(NAVA_SOURCE_DIR) + "/build/test_brava_" + std::to_string(::getpid()));
    std::println("brava_test OK");
}
