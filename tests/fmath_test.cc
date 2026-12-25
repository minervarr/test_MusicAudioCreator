// Stage B2 of docs/24: own mathematical functions, the same result on any computer.
//   1. correctly rounded against the 256-bit oracle (BigFixed) on thousands of arguments
//   2. agreement with this computer's libm (reported; at most 1 ulp apart)
//   3. guardian: no file that defines a value of an export calls the system's transcendental functions
#undef NDEBUG
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <filesystem>
#include <fstream>
#include <print>
#include <random>
#include <sstream>
#include <string>
#include <vector>

#include "nava/fmath.hh"
#include "nava/precision.hh"

using namespace nava;
constexpr int P = 256;

static BigFixed inv(const BigFixed& a, double guess) {   // Newton: y <- y (2 - a y)
    BigFixed y = BigFixed::from_double(guess, P);
    const BigFixed two = BigFixed::from_int(2, P);
    for (int i = 0; i < 9; ++i) y = y * (two - a * y);
    return y;
}
static const BigFixed& inv_two_pi() {
    static const BigFixed v = inv(BigFixed::pi(P).mul_small(2), 1.0 / (2.0 * 3.141592653589793));
    return v;
}
static BigFixed big_exp(const BigFixed& x) {   // exp of any sign (BigFixed::exp on |x|, then the inverse)
    if (!x.negative()) return x.exp();
    const BigFixed e = (-x).exp();
    return inv(e, 1.0 / e.to_double());
}
static double o_sin(double x) {
    BigFixed f = BigFixed::from_double(x, P) * inv_two_pi();
    if (f.negative()) return -(( -f).sin2pi()).to_double();
    return f.sin2pi().to_double();
}
static double o_cos(double x) { BigFixed f = BigFixed::from_double(std::fabs(x), P) * inv_two_pi(); return f.cos2pi().to_double(); }
static double o_exp(double x) { return big_exp(BigFixed::from_double(x, P)).to_double(); }
static double o_exp2(double x) { return big_exp(BigFixed::from_double(x, P) * BigFixed::ln2(P)).to_double(); }
static BigFixed big_log(double x) {   // Newton on exp
    BigFixed y = BigFixed::from_double(std::log(x), P);
    const BigFixed bx = BigFixed::from_double(x, P), one = BigFixed::from_int(1, P);
    for (int i = 0; i < 5; ++i) y = y + bx * big_exp(-y) - one;
    return y;
}
static double o_log(double x) { return big_log(x).to_double(); }
static double o_log10(double x) { return (big_log(x) * inv(BigFixed::ln10(P), 1.0 / 2.302585092994046)).to_double(); }

static std::int64_t ulps(double a, double b) {
    if (a == b) return 0;
    std::int64_t ia, ib;
    std::memcpy(&ia, &a, 8); std::memcpy(&ib, &b, 8);
    if (ia < 0) ia = INT64_MIN - ia;
    if (ib < 0) ib = INT64_MIN - ib;
    return ia > ib ? ia - ib : ib - ia;
}

template <class F, class O, class L>
static void check(const char* name, F f, O oracle, L libm, const std::vector<double>& xs) {
    int libm_same = 0;
    std::int64_t libm_worst = 0;
    for (double x : xs) {
        const double v = f(x), o = oracle(x);
        if (v != o) { std::println("{}({:a}) = {:a}, oraculo {:a}", name, x, v, o); assert(false); }
        const double l = libm(x);
        libm_same += l == v;
        libm_worst = std::max(libm_worst, ulps(l, v));
    }
    std::println("{:6}: {} argumentos correctamente redondeados (oraculo de {} bits); libm de este equipo igual en {}, a lo sumo {} ulp",
                 name, xs.size(), P, libm_same, libm_worst);
    assert(libm_worst <= 1);
}

static void guardian() {
    // files that define values of an export (render.cc is the old preview renderer for Matrix_Player: not an export)
    const char* banned[] = {"std::sin(", "std::cos(", "std::tan(", "std::exp(", "std::exp2(", "std::expm1(", "std::log(", "std::log2(",
                            "std::log10(", "std::log1p(", "std::pow(", "std::polar(", "std::hypot(", "std::atan(", "std::atan2(",
                            "std::asin(", "std::acos(", "std::sinh(", "std::cosh(", "std::tanh(", "std::cbrt(", "std::erf("};
    int files = 0;
    for (auto& e : std::filesystem::directory_iterator(std::string(NAVA_SRC_DIR) + "/src")) {
        const std::string name = e.path().filename().string();
        if (name == "render.cc" || name == "fmath.cc" || name == "nava_c.cc") continue;
        std::ifstream f(e.path());
        std::stringstream ss; ss << f.rdbuf();
        const std::string s = ss.str();
        for (const char* b : banned)
            if (s.find(b) != std::string::npos) { std::println("{} usa {} (use nava::fm, docs/24 etapa B2)", name, b); assert(false); }
        ++files;
    }
    std::println("guardian: {} archivos de src/ sin funciones matematicas del sistema", files);
}

int main() {
    std::mt19937_64 rng(24);
    auto uni = [&](double a, double b) { return std::uniform_real_distribution<double>(a, b)(rng); };
    std::vector<double> trig, ex, ex2, lg;
    for (int i = 0; i < 1500; ++i) trig.push_back(uni(-10.0, 10.0));
    for (int i = 0; i < 300; ++i) trig.push_back(uni(-1e5, 1e5));
    for (int i = 0; i < 100; ++i) trig.push_back(std::ldexp(uni(0.5, 1.0), -static_cast<int>(i % 40) - 1));
    for (int i = 0; i < 1000; ++i) ex.push_back(uni(-30.0, 30.0));
    for (int i = 0; i < 1000; ++i) ex2.push_back(uni(-40.0, 40.0));
    for (int i = 0; i < 1000; ++i) lg.push_back(std::exp(uni(-30.0, 30.0)));
    check("sin", [](double x) { return fm::sin(x); }, o_sin, [](double x) { return std::sin(x); }, trig);
    check("cos", [](double x) { return fm::cos(x); }, o_cos, [](double x) { return std::cos(x); }, trig);
    check("exp", [](double x) { return fm::exp(x); }, o_exp, [](double x) { return std::exp(x); }, ex);
    check("exp2", [](double x) { return fm::exp2(x); }, o_exp2, [](double x) { return std::exp2(x); }, ex2);
    check("log", [](double x) { return fm::log(x); }, o_log, [](double x) { return std::log(x); }, lg);
    check("log10", [](double x) { return fm::log10(x); }, o_log10, [](double x) { return std::log10(x); }, lg);
    // pow: x^y = exp(y log x); small integer powers by products
    for (int i = 0; i < 300; ++i) {
        const double x = uni(0.01, 100.0), y = uni(-5.0, 5.0);
        const double o = big_exp(big_log(x) * BigFixed::from_double(y, P)).to_double();
        if (fm::pow(x, y) != o) { std::println("pow({:a}, {:a}) = {:a}, oraculo {:a}", x, y, fm::pow(x, y), o); assert(false); }
        assert(ulps(fm::pow(x, y), std::pow(x, y)) <= 1);
        assert(ulps(fm::pow(x, 3.0), std::pow(x, 3.0)) <= 1);
    }
    std::println("pow   : 300 argumentos correctamente redondeados; potencias enteras pequenas por productos");
    for (int k = -60; k <= 60; ++k) assert(fm::exp2(k) == std::ldexp(1.0, k));
    assert(fm::pow(-2.0, 3.0) == -8.0 && fm::pow(10.0, 0.0) == 1.0 && fm::pow(0.0, 2.0) == 0.0);
    // hypot and the long double versions
    for (int i = 0; i < 1000; ++i) {
        const double a = uni(-10, 10), b = uni(-10, 10);
        assert(ulps(fm::hypot(a, b), std::hypot(a, b)) <= 1);
        const long double la = a, lb = b;
        assert(std::fabs(fm::sin(la) - std::sin(la)) <= 4 * std::numeric_limits<long double>::epsilon());
        assert(std::fabs(fm::hypot(la, lb) - std::hypot(la, lb)) <= 4 * std::numeric_limits<long double>::epsilon() * std::hypot(la, lb));
    }
    {   // the price (information): own sin against libm's
        volatile double sink = 0;
        auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < 200000; ++i) sink = sink + fm::sin(i * 0.001);
        auto t1 = std::chrono::steady_clock::now();
        for (int i = 0; i < 200000; ++i) sink = sink + std::sin(i * 0.001);
        auto t2 = std::chrono::steady_clock::now();
        std::println("precio: sin propio {:.0f} ns, libm {:.0f} ns por llamada",
                     std::chrono::duration<double, std::nano>(t1 - t0).count() / 2e5, std::chrono::duration<double, std::nano>(t2 - t1).count() / 2e5);
    }
    guardian();
    std::println("fmath_test OK");
}
