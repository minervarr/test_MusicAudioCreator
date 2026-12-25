// Toolchain smoke test: proves the C++23 standard library pieces the project
// relies on compile and link, and that the nava library is wired up.
#undef NDEBUG
#include <cassert>
#include <expected>
#include <print>

#include "nava/version.hh"

static std::expected<int, int> half(int x) {
    if (x % 2 != 0) return std::unexpected(x);
    return x / 2;
}

int main() {
    assert(nava::format_version() == 0);
    assert(!nava::version().empty());
    assert(half(4).value() == 2);
    assert(!half(3).has_value());
    std::println("smoke ok: nava {} (format {})", nava::version(), nava::format_version());
    return 0;
}
