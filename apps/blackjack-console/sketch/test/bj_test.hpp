// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Smallest test frame for the host tests of the sketch logic.
/**
 * The logic of the sketch has no dependency on the hardware, and its tests
 * have none on a test library: one header, the host compiler, nothing to
 * install on the board or on the workstation. A test is a function declared
 * with BJ_TEST; a check that fails is printed with file and line and the
 * program ends with a status different from zero.
 */

#ifndef BLACKJACK_CONSOLE__TEST__BJ_TEST_HPP_
#define BLACKJACK_CONSOLE__TEST__BJ_TEST_HPP_

#include <cstdio>
#include <cstring>
#include <vector>

namespace bj_test
{

struct Case
{
  const char * name;
  void (* run)();
};

inline std::vector<Case> & cases()
{
  static std::vector<Case> all;
  return all;
}

inline int & failures()
{
  static int count = 0;
  return count;
}

struct Registrar
{
  Registrar(const char * name, void (* run)())
  {
    cases().push_back({name, run});
  }
};

inline void fail(const char * file, int line, const char * text)
{
  std::printf("  FAILED %s:%d: %s\n", file, line, text);
  failures()++;
}

inline int runAll()
{
  for (const Case & one : cases()) {
    const int before = failures();
    one.run();
    std::printf("%s %s\n", failures() == before ? "ok  " : "FAIL", one.name);
  }
  std::printf("%zu tests, %d failed checks\n", cases().size(), failures());
  return failures() == 0 ? 0 : 1;
}

}  // namespace bj_test

#define BJ_TEST(name) \
  static void name(); \
  static bj_test::Registrar registrar_ ## name(#name, name); \
  static void name()

#define EXPECT(condition) \
  do { \
    if (!(condition)) { \
      bj_test::fail(__FILE__, __LINE__, #condition); \
    } \
  } while (false)

#define EXPECT_TEXT(text, expected) \
  do { \
    if (std::strcmp((text), (expected)) != 0) { \
      bj_test::fail(__FILE__, __LINE__, #text " is not " #expected); \
      std::printf("    got: %s\n", (text)); \
    } \
  } while (false)

#endif  // BLACKJACK_CONSOLE__TEST__BJ_TEST_HPP_
