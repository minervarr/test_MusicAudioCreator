#undef NDEBUG
#include <cassert>
#include <cstdint>
#include <stdexcept>
#include <print>
#include "nava/rational.hh"
using namespace nava;

static bool throws_overflow() {
    try { (void)(make_rational(INT64_MAX, 1) * make_rational(INT64_MAX, 1)); } catch (const std::overflow_error&) { return true; }
    return false;
}

int main() {
    assert(parse_rational("0.25") == (Rational{1, 4}));
    assert(parse_rational("3") == (Rational{3, 1}));
    assert(parse_rational("-18") == (Rational{-18, 1}));
    assert(parse_rational("1/3").has_value());
    assert(*parse_rational("1/3") + *parse_rational("1/6") == (Rational{1, 2}));
    assert(*parse_rational("4/8") == (Rational{1, 2}));
    assert(*parse_rational("-1/2") == (Rational{-1, 2}));
    for (auto bad : {"1/0", "", "abc", "1/-2", "1//2", "-", ".", "1.2.3", "1/", "/2"})
        assert(!parse_rational(bad).has_value());
    assert(!parse_rational("99999999999999999999").has_value());
    assert(throws_overflow());
    assert(Rational{1, 2} < Rational{2, 3});
    assert((Rational{1, 3} - Rational{1, 2}) == (Rational{-1, 6}));
    assert((Rational{2, 3} / Rational{4, 3}) == (Rational{1, 2}));
    assert(to_double(Rational{1, 4}) == 0.25);
    std::println("rational ok");
}
