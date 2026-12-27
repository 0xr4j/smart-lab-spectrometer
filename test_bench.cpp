// Host regression for the no-output Arduino sketch.
#include <cassert>
#include <sstream>
#include <string>
unsigned long tick = 0;
unsigned long millis() { return tick; }
struct Port {
  std::string in;
  std::ostringstream out;
  void begin(int) {}
  int available() { return !in.empty(); }
  char read() { char c = in[0]; in.erase(0,1); return c; }
  template<typename T> void print(T x) { out << x; }
  template<typename T> void println(T x) { out << x << "\n"; }
} Serial;
#include "SmartLabBench/SmartLabBench.ino"
std::string sendLine(std::string command) {
  Serial.in = command + "\n";
  Serial.out.str("");
  while (Serial.available()) loop();
  return Serial.out.str();
}
int main() {
  setup();
  assert(sendLine("ID?")=="SL1 BENCH\n");
  assert(sendLine("SET light_pct 33")=="STATE 0 0 25 0\n");
  sendLine("ARM");
  assert(sendLine("SET light_pct 33")=="STATE 1 33 25 0\n");
  assert(sendLine("SET temperature_C 35")=="STATE 1 33 35 0\n");
  assert(sendLine("SET field_V_cm -3")=="STATE 1 33 35 -3\n");
  tick=2600;
  assert(sendLine("READ")=="STATE 0 0 25 0\n");
  sendLine("ARM");
  assert(sendLine("SET light_pct 120")=="STATE 0 0 25 0\n");
  sendLine("ARM");
  assert(sendLine("OFF")=="STATE 0 0 25 0\n");
}