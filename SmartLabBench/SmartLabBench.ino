// SL1 bench simulator. No pins or physical actuators are used.
#include <stdlib.h>
#include <string.h>
#include <math.h>
bool armed = false;
float light = 0, temperature = 25, field = 0;
unsigned long last = 0;
char line[80];
unsigned int used = 0;

void disarm() {
  armed = false;
  light = field = 0;
  temperature = 25;
}
void respond() {
  Serial.print("STATE ");
  Serial.print(armed ? 1 : 0);
  Serial.print(" "); Serial.print(light);
  Serial.print(" "); Serial.print(temperature);
  Serial.print(" "); Serial.println(field);
}
bool setValue(char *key, char *val) {
  if (!armed || !key || !val) return false;
  char *end;
  float v = strtod(val, &end);
  if (*end || !isfinite(v)) return false;
  if (!strcmp(key,"light_pct") && v >= 0 && v <= 100) light = v;
  else if (!strcmp(key,"temperature_C") && v >= 15 && v <= 40) temperature = v;
  else if (!strcmp(key,"field_V_cm") && v >= -10 && v <= 10) field = v;
  else return false;
  return true;
}
void handle() {
  if (!strcmp(line,"ID?")) {
    disarm();
    Serial.println("SL1 BENCH");
    return;
  }
  if (!strcmp(line,"OFF")) disarm();
  else if (!strcmp(line,"ARM")) armed = true;
  else if (!strncmp(line,"SET ",4)) {
    char *key = strtok(line+4," ");
    char *value = strtok(NULL," ");
    if (strtok(NULL," ") || !setValue(key,value)) disarm();
  } else if (strcmp(line,"READ")) disarm();
  last = millis();
  respond();
}
void setup() { Serial.begin(115200); }
void loop() {
  if (armed && millis()-last >= 2500UL) disarm();
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == '\n') {
    if (used < sizeof(line)) {
      line[used] = 0;
      handle();
    }
    used = 0;
  } else if (c != '\r') {
    if (used < sizeof(line)) line[used++] = c;
    else disarm();
  }
}
