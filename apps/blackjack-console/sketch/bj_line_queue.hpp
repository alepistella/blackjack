// SPDX-FileCopyrightText: 2026 Alessandro Pistella
// SPDX-License-Identifier: Apache-2.0

/// \file
/// \brief Fixed-size queue of text lines between two contexts of the sketch.

#ifndef BLACKJACK_CONSOLE__BJ_LINE_QUEUE_HPP_
#define BLACKJACK_CONSOLE__BJ_LINE_QUEUE_HPP_

#include <Arduino.h>

namespace bj
{

/// Ring of N - 1 text lines with one writer and one reader.
/**
 * The writer and the reader may run in different threads: the Bridge calls
 * its handlers in a thread of its own, loop() reads. With one writer and one
 * reader no lock is needed: each side changes only its own index.
 *
 * \tparam N number of slots; the queue holds at most N - 1 lines.
 */
template <uint8_t N>
class LineQueue
{
public:
  /// Add a line at the end.
  /**
   * \param[in] line text to queue.
   * \return false when the queue is full; the line is dropped and counted.
   */
  bool push(const String & line)
  {
    const uint8_t next = static_cast<uint8_t>((head_ + 1) % N);
    if (next == tail_) {
      dropped_ = dropped_ + 1;
      return false;
    }
    lines_[head_] = line;
    head_ = next;
    return true;
  }

  /// Take the oldest line.
  /**
   * \param[out] line receives the text.
   * \return false when the queue is empty.
   */
  bool pop(String & line)
  {
    if (tail_ == head_) {
      return false;
    }
    line = lines_[tail_];
    tail_ = static_cast<uint8_t>((tail_ + 1) % N);
    return true;
  }

  /// \return true when no line is waiting.
  bool empty() const
  {
    return tail_ == head_;
  }

  /// \return number of lines dropped because the queue was full.
  uint32_t dropped() const
  {
    return dropped_;
  }

private:
  String lines_[N];
  volatile uint8_t head_ = 0;
  volatile uint8_t tail_ = 0;
  volatile uint32_t dropped_ = 0;
};

}  // namespace bj

#endif  // BLACKJACK_CONSOLE__BJ_LINE_QUEUE_HPP_
