# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Host tests of the sketch logic (BJ-SRS-QLT-011). Nothing of the Arduino core
# is needed: the units under test include only <stdint.h> and <stddef.h>.
#
#   make test      build with every warning as an error, run the tests
#   make coverage  the same, then lines and branches of the units (gcov);
#                  fails below 100 %
#   make clean

CXX ?= g++
CXXFLAGS = -std=c++17 -O0 -g -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror \
           -fno-exceptions -fno-rtti
UNITS = ../safety_gate.cpp
TESTS = test_safety_gate.cpp
# The whole sketch, built against the stand-in for the Arduino core in host/.
SKETCH = ../bj_state_machine.cpp ../bj_sketch_log.cpp ../uart_relay.cpp ../matrix_show.cpp \
         ../bridge_link.cpp ../safety_gate.cpp host/host_arduino.cpp
SKETCH_FLAGS = -std=c++17 -O0 -g -Wall -Wextra -Werror -Ihost
BUILD = build

.PHONY: test coverage clean

test: $(BUILD)/host_tests $(BUILD)/sketch_tests
	$(BUILD)/host_tests
	$(BUILD)/sketch_tests

$(BUILD)/sketch_tests: $(SKETCH) test_sketch_on_host.cpp bj_test.hpp ../sketch.ino $(wildcard ../*.hpp host/*.h)
	mkdir -p $(BUILD)
	$(CXX) $(SKETCH_FLAGS) -o $@ $(SKETCH) test_sketch_on_host.cpp

$(BUILD)/host_tests: $(UNITS) $(TESTS) bj_test.hpp ../safety_gate.hpp
	mkdir -p $(BUILD)
	$(CXX) $(CXXFLAGS) $(EXTRA) -o $@ $(UNITS) $(TESTS)

coverage: clean
	$(MAKE) -s test EXTRA=--coverage
	gcov -b -o $(BUILD) $(BUILD)/host_tests-safety_gate.gcno > $(BUILD)/gcov.txt 2>&1 || true
	mv -f *.gcov $(BUILD)/ 2>/dev/null || true
	@awk '/^File .*safety_gate.cpp/ {unit = 1} unit && /^Lines executed/ {print "safety_gate.cpp: " $$0; if ($$0 !~ /executed:100.00%/) bad = 1} unit && /^Taken at least once/ {print "safety_gate.cpp: branches " $$0; if ($$0 !~ /once:100.00%/) bad = 1; unit = 0} END {exit bad}' $(BUILD)/gcov.txt

clean:
	rm -rf $(BUILD)
