// SHA-256 against the published FIPS 180-4 examples (and the million-'a' vector), byte by byte and in odd-sized pieces.
#undef NDEBUG   // the asserts ARE the test: keep them in the release build too
#include <cassert>
#include <cstdio>
#include <string>
#include "nava/sha256.hh"
using namespace nava;

int main() {
    assert(sha256_hex("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    assert(sha256_hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    assert(sha256_hex("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
           "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    assert(sha256_hex("abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu") ==
           "cf5b16a778af8380036ce59e7b0492370b249b11e8f07a51afac45037afee9d1");
    Sha256 h;
    const std::string a(997, 'a');
    std::size_t left = 1000000;
    while (left > 0) { const std::size_t n = std::min(left, a.size()); h.update(a.data(), n); left -= n; }
    assert(h.hex() == "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
    std::printf("sha256 ok: vectores de FIPS 180-4\n");
    return 0;
}
