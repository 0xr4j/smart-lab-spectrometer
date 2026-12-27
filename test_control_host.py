"""Host tests of the actual control logic. Hardware stubs only."""

from test_control_build import fixture
import tempfile, subprocess
from motras_experiment_gui.accessory import parse_v2

mock = r"""
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <cctype>
#include <iostream>
#include <string>
#include <cassert>
using std::isfinite;
using std::string;
typedef unsigned char byte;
#define F(x) x
#define meterFake 1
enum {LOW=0,HIGH,INPUT_PULLUP,OUTPUT,WDTO_2S,MAX31865_3WIRE,MAX31856_TCTYPE_K,A0=14,A1,A2,A3,A4,A5};
int MCUSR=0, pins[24]={0};
unsigned long ticks=100;
float temp=20;
unsigned long millis(){return ticks++;}
unsigned long micros(){return ticks*1000;}
void digitalWrite(int pin,int value){pins[pin]=value;}
int digitalRead(int pin){return pins[pin];}
void analogWrite(int pin,int value){pins[pin]=value;}
void pinMode(int,int){}
void wdt_enable(int){}
void wdt_disable(){}
void wdt_reset(){}
void delayMicroseconds(int){}
struct Bus{
  void begin(){}
  void setWireTimeout(int,bool){}
  void clearWireTimeoutFlag(){}
  bool getWireTimeoutFlag(){return false;}
}Wire;
struct TMAG5273{
  int begin(){return 1;}
  int isConnected(){return 0;}
  int getMagneticChannel(){return 1;}
  float getZData(){return 0.4f;}
};
struct Adafruit_MAX31865{
  Adafruit_MAX31865(int){}
  void begin(int){}
  float temperature(float,float){return temp;}
  int readFault(){return 0;}
  void clearFault(){}
};
struct Adafruit_MAX31856{
  Adafruit_MAX31856(int){}
  bool begin(){return true;}
  void setThermocoupleType(int){}
  int getThermocoupleType(){return MAX31856_TCTYPE_K;}
  int readFault(){return 0;}
  float readThermocoupleTemperature(){return -195;}
};
struct Port {
  string rx;
  void begin(int){}
  bool available(){return !rx.empty();}
  char read(){char c=rx.front();rx.erase(0,1);return c;}
  void write(char c){std::cout<<c;}
  template<class T>void print(T v,int=0){std::cout<<v;}
  void println(){std::cout<<"\n";}
  template<class T>void println(T v){std::cout<<v<<"\n";}
}Serial;
struct SoftwareSerial:Port{
  SoftwareSerial(int,int){}
  void print(const char*){}
  void println(float,int){}
  void println(const char* c){
    if(!strcmp(c,"*IDN?"))rx=string("KEITHLEY INSTRUMENTS INC.,MODEL ")+MODEL+",123,1\n";
    else if(!strcmp(c,":SYST:ERR?"))rx="0,No error\n";
    else if(strstr(c,":READ?"))rx="0.5,0.00001\n";
    else if(strchr(c,'?'))rx="0.001\n";
  }
};
"""
exercise = r"""
void issue(const char* cmd){Serial.rx=string(cmd)+"\n";loop();}
int main(){
 setup();
 issue("ID?");issue("OFF");
 pins[cfg::permitPin]=HIGH;issue("ARM");assert(!armed);
 pins[cfg::permitPin]=LOW;issue("ARM");assert(armed);
 issue("SET light_pct 25");assert(light>24&&light<=25);
 issue("SET temperature_C 30");assert(heating);
 issue("SET supply_on 1");assert(power);
 issue("SET coil_A 0.05");assert(coil>0);
 issue("SET field_V_cm 1");assert(sourcing&&demandV==0.5);
 issue("SET home 1");assert(homing);
 ticks+=5;loop();pins[cfg::homePin]=HIGH;ticks+=5;loop();
 pins[cfg::homePin]=LOW;ticks+=5;loop();assert(pos==0&&!homing);
 issue("SET excitation_nm 201");for(int i=0;i<12;i++){ticks+=5;loop();}
 assert(pos==10);issue("READ");
 pins[cfg::permitPin]=HIGH;loop();assert(!armed&&!heating&&!sourcing&&!power&&light==0&&pos==-1);
 pins[cfg::permitPin]=LOW;issue("ARM");issue("SET excitation_nm 201");assert(!armed);
 issue("ARM");issue("SET supply_on 0.5");assert(!armed);
 issue("ARM");issue("SET temperature_C 30");temp=41;sample();loop();assert(!armed&&!heating);
 temp=20;sample();issue("ARM");ticks+=1300;sample();issue("POLL");ticks+=1300;sample();issue("POLL");assert(!armed);
 issue("OFF");
}
"""
with tempfile.TemporaryDirectory() as root:
    d = fixture(root)
    source = (d / "SmartLabControl.ino").read_text()
    source = "\n".join(x for x in source.splitlines() if not x.startswith("#include <"))
    for model in ["2400", "2450"]:
        config = d / "Config.h"
        config.write_text(config.read_text().replace("model=2400;", f"model={model};"))
        cpp = d / "unit.cpp"
        cpp.write_text('#define MODEL "' + model + '"\n' + mock + source + exercise)
        exe = d / "test.exe"
        subprocess.run(["g++", "-std=c++11", str(cpp), "-o", str(exe)], check=True)
        frames = subprocess.check_output([str(exe)], text=True, timeout=8).splitlines()
        assert frames[0] == "SL2 LAB_AVR 255 TIME1", frames[0]
        replies = [parse_v2(line) for line in frames[1:]]
        assert any(x["excitation_nm"] == 201 for x in replies)
        print(model, len(replies), "firmware frames PASS")
