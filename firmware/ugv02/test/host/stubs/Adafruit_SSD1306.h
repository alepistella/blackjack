// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Stand-in of the display library: the picture and the text printed in it.

#ifndef BLACKJACK_BASE_FW__TEST__HOST__STUBS__ADAFRUIT_SSD1306_H_
#define BLACKJACK_BASE_FW__TEST__HOST__STUBS__ADAFRUIT_SSD1306_H_

#include <string>
#include <vector>

#include "Arduino.h"
#include "Wire.h"

#define SSD1306_WHITE 1

/// Picture of 128 by 32 pixels, one bit per pixel in pages of 8 rows, as the library keeps it.
class Adafruit_SSD1306
{
public:
  std::vector<std::string> printed;
  /// Text size and top row in force when each text was printed.
  std::vector<uint8_t> printed_size;
  std::vector<int16_t> printed_top;
  /// Left column in force when each text was printed.
  std::vector<int16_t> printed_left;
  /// Whole pictures sent with the call of the library.
  int shown = 0;

  void clearDisplay()
  {
    memset(buffer_, 0, sizeof(buffer_));
    printed.clear();
    printed_size.clear();
    printed_top.clear();
    printed_left.clear();
  }
  void fillRect(int16_t left, int16_t top, int16_t width, int16_t height, uint16_t color)
  {
    (void)color;
    for (int16_t y = top; y < top + height; y++) {
      for (int16_t x = left; x < left + width; x++) {
        if (x >= 0 && x < 128 && y >= 0 && y < 32) {
          buffer_[(y / 8) * 128 + x] |= static_cast<uint8_t>(1 << (y % 8));
        }
      }
    }
  }
  void drawRect(int16_t left, int16_t top, int16_t width, int16_t height, uint16_t color)
  {
    fillRect(left, top, width, 1, color);
    fillRect(left, static_cast<int16_t>(top + height - 1), width, 1, color);
    fillRect(left, top, 1, height, color);
    fillRect(static_cast<int16_t>(left + width - 1), top, 1, height, color);
  }
  void drawFastHLine(int16_t left, int16_t top, int16_t width, uint16_t color)
  {
    fillRect(left, top, width, 1, color);
  }
  void drawFastVLine(int16_t left, int16_t top, int16_t height, uint16_t color)
  {
    fillRect(left, top, 1, height, color);
  }
  void drawBitmap(
    int16_t left, int16_t top, const uint8_t * bitmap, int16_t width, int16_t height,
    uint16_t color)
  {
    (void)color;
    // As the library: rows of whole bytes, drawn at the place given, clipped to the display.
    const int16_t row_bytes = static_cast<int16_t>((width + 7) / 8);
    for (int16_t y = 0; y < height; y++) {
      for (int16_t x = 0; x < width; x++) {
        const int16_t column = static_cast<int16_t>(left + x);
        const int16_t row = static_cast<int16_t>(top + y);
        if (column < 0 || column >= 128 || row < 0 || row >= 32) {
          continue;
        }
        if (bitmap[y * row_bytes + x / 8] & (0x80 >> (x % 8))) {
          buffer_[(row / 8) * 128 + column] |= static_cast<uint8_t>(1 << (row % 8));
        }
      }
    }
  }
  void setTextSize(uint8_t size)
  {
    size_ = size;
  }
  void setTextColor(uint16_t color)
  {
    (void)color;
  }
  void setCursor(int16_t left, int16_t top)
  {
    left_ = left;
    top_ = top;
  }
  void print(const char * text)
  {
    note(text);
  }
  void println(const String & text)
  {
    note(text);
  }
  /// As the library: the bus is left at 100 kHz after the transfer.
  void display()
  {
    shown++;
    Wire.setClock(100000);
  }
  uint8_t * getBuffer()
  {
    return buffer_;
  }

private:
  /// As the library: a character whose cell of 6 columns times the size would pass the
  /// right edge is drawn at the start of the next line of text. The place noted is the
  /// one where the first character is drawn.
  void note(const std::string & text)
  {
    if (!text.empty() && left_ + size_ * 6 > 128) {
      left_ = 0;
      top_ = static_cast<int16_t>(top_ + size_ * 8);
    }
    printed.push_back(text);
    printed_size.push_back(size_);
    printed_top.push_back(top_);
    printed_left.push_back(left_);
  }

  uint8_t buffer_[512] = {};
  uint8_t size_ = 1;
  int16_t top_ = 0;
  int16_t left_ = 0;
};

#endif  // BLACKJACK_BASE_FW__TEST__HOST__STUBS__ADAFRUIT_SSD1306_H_
