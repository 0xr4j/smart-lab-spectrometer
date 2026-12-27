#include <SPI.h>
#include <Wire.h>
#include <Adafruit_MAX31865.h>
#include <Adafruit_MAX31856.h>
#include <SparkFun_TMAG5273_Arduino_Library.h>
#include <avr/wdt.h>
#include "Config.h"
#include <SoftwareSerial.h>
SoftwareSerial &smuPort(){static SoftwareSerial uart(2,3);return uart;}
#define meter smuPort()
long pos=-1, goal=-1, remaining=0;
bool homing=false, releasing=false;
unsigned long prevStep=0;


Adafruit_MAX31865 pt(cfg::rtdCS);
Adafruit_MAX31856 tc(cfg::tcCS);
TMAG5273 hallProbe;
bool tcOK=false, hallOK=false, armed=false, heating=false, power=false, sourcing=false, identified=false;
float rt=NAN, jt=NAN, bz=NAN, target=NAN, light=0, coil=0, demandV=0, measuredV=NAN, current=NAN;
unsigned long sampleId=0, rtAt=0, tcAt=0, hallAt=0;
unsigned long heartbeat=0, started=0, sampled=0, heatStart=0, queried=0;
const char *fault="OK";
char frame[80];
byte used=0;
bool discard=false;

float feedback(){ return cfg::useTC ? jt : rt; }
bool number(const char *s, float &v){
  if(!s || !*s) return false;
  char *end;
  v=strtod(s,&end);
  return end!=s && !*end && isfinite(v);
}
void shut(const char *reason){
  if(cfg::enabled) digitalWrite(cfg::enablePin,LOW);
  if(cfg::heater) digitalWrite(cfg::heatPin,LOW);
  if(cfg::light) analogWrite(cfg::lightPin,0);
  if(cfg::magnet) analogWrite(cfg::coilPin,0);
  if(cfg::supply) digitalWrite(cfg::supplyPin,LOW);
  if(cfg::smu && identified) meter.println(F(":OUTP OFF"));
  homing=releasing=false;remaining=0;pos=goal=-1;
  armed=heating=power=sourcing=false;
  light=coil=demandV=0;
  target=measuredV=current=NAN;
  fault=reason;
}
bool query(const char *q,char *buf,byte n){
  if(meter.available())return false;
  meter.println(q);
  unsigned long t=millis();
  byte i=0;
  while(millis()-t<350){
    if(digitalRead(cfg::permitPin)!=LOW)return false;
    if(!meter.available())continue;
    char c=meter.read();
    if(c=='\n'){buf[i]=0;return i>0;}
    if(c!='\r'){if(i>=n-1)return false;buf[i++]=c;}
  }
  return false;
}
bool prepareSMU(){
  char line[100];
  if(!query("*IDN?",line,sizeof(line)))return false;
  for(char *p=line;*p;p++) *p=toupper(*p);
  if(strncmp(line,"KEITHLEY INSTRUMENTS",20) || !strstr(line,cfg::model==2400?",MODEL 2400,":",MODEL 2450,"))return false;
  identified=true;
  meter.println(F(":OUTP OFF"));
  meter.println(F("*RST"));
  meter.println(F(":SOUR:FUNC VOLT"));
  if(cfg::model==2400)meter.println(F(":SOUR:VOLT:MODE FIX"));
  meter.print(F(":SOUR:VOLT:RANG "));meter.println(cfg::maxVolt,6);
  if(cfg::model==2450){
    meter.println(F(":SOUR:VOLT 0"));
    meter.println(F(":SOUR:VOLT:READ:BACK ON"));
    meter.println(F(":SENS:FUNC 'CURR'"));
    meter.print(F(":SOUR:VOLT:ILIM "));meter.println(cfg::complianceA,9);
    float check;
    return query(":SYST:ERR?",line,sizeof(line)) && (!strncmp(line,"0,",2)||!strncmp(line,"+0,",3))
      && query(":SOUR:VOLT:ILIM?",line,sizeof(line)) && number(line,check)
      && check>0 && check<=cfg::complianceA;
  }
  meter.println(F(":SOUR:VOLT:LEV 0"));
  meter.println(F(":SENS:FUNC:CONC ON"));
  meter.println(F(":SENS:FUNC 'VOLT','CURR'"));
  meter.println(F(":SENS:CURR:RANG:AUTO ON"));
  meter.print(F(":SENS:CURR:PROT "));meter.println(cfg::complianceA,9);
  meter.println(F(":FORM:ELEM VOLT,CURR"));
  float check;
  return query(":SYST:ERR?",line,sizeof(line)) && (!strncmp(line,"0,",2)||!strncmp(line,"+0,",3))
    && query(":SENS:CURR:PROT?",line,sizeof(line)) && number(line,check)
    && check>0 && check<=cfg::complianceA;
}
bool readSMU(){
  char line[72];
  if(!query(cfg::model==2400?":READ?":":READ? \"defbuffer1\", SOUR, READ",line,sizeof(line)))return false;
  char *sep=strchr(line,',');
  if(!sep)return false;
  *sep++=0;
  queried=millis();
  return number(line,measuredV)&&number(sep,current)&&fabs(current)<cfg::complianceA&&fabs(measuredV)<=cfg::maxVolt;
}
void sample(){
  if(cfg::rtd){
    rt=pt.temperature(cfg::nominalOhm,cfg::referenceOhm);
    rtAt=millis();
    if(pt.readFault() || !isfinite(rt)||rt < -200 || rt>850){rt=NAN;pt.clearFault();}
  }
  if(cfg::thermocouple && tcOK){
    jt=tc.readThermocoupleTemperature();
    tcAt=millis();
    if(tc.getThermocoupleType()!=cfg::tcType || tc.readFault() || !isfinite(jt))jt=NAN;
  }
  if(cfg::hall){
    bz=NAN;
    if(hallOK && hallProbe.isConnected()==0 && hallProbe.getMagneticChannel()!=0){
      Wire.clearWireTimeoutFlag();
      float z=hallProbe.getZData();hallAt=millis();
      if(isfinite(z)&&!Wire.getWireTimeoutFlag())bz=z;
    }
  }
  sampled=millis();sampleId++;
}
const char *unsafeReason(){
  if(!cfg::enabled)return "MONITOR";
  if(digitalRead(cfg::permitPin)!=LOW)return "PERMIT";
  if(millis()-sampled>1500)return "STALE";
  if(cfg::heater && (!isfinite(feedback()) || feedback() < -200 || feedback()>=cfg::tripC))return "TEMP";
  if(cfg::magnet && (!isfinite(bz)||fabs(bz)>=cfg::maxAbsBz_mT))return "HALL";
  if(armed && (millis()-heartbeat>=2500UL || millis()-started>=cfg::maxSessionMs))return "TIMEOUT";
  if(heating && (millis()-heatStart)*0.001>=cfg::maxContinuousHeatSeconds)return "HEAT_TIME";
  return nullptr;
}
void moveAxis(){
  if(!cfg::mono || !armed || (!homing && pos==goal))return;
  if(micros()-prevStep<cfg::stepUs)return;
  bool home=digitalRead(cfg::homePin)==HIGH; // normally closed to ground
  if(homing){
    if(!releasing && home){
      if(remaining==cfg::travel){shut("HOME");return;}
      releasing=true;remaining=cfg::releaseBudget;
    }
    if(releasing && !home){
      homing=releasing=false;pos=goal=0;return;
    }
    if(remaining--<=0){shut("HOME");return;}
  }else if(home){shut("HOME");return;}
  digitalWrite(cfg::dirPin,(homing?releasing:goal>pos)?HIGH:LOW);
  delayMicroseconds(5);digitalWrite(cfg::stepPin,HIGH);
  delayMicroseconds(5);digitalWrite(cfg::stepPin,LOW);prevStep=micros();
  if(!homing)pos+=goal>pos?1:-1;
}
void regulate(){
  if(!armed)return;
  if(cfg::mono && !homing && pos>=0 && digitalRead(cfg::homePin)==HIGH){shut("HOME");return;}
  const char *failure=unsafeReason();
  if(failure){shut(failure);return;}
  if(cfg::heater && isfinite(target)){
    if(feedback()>=target)heating=false;
    else if(!heating && feedback()<=target-cfg::deadbandC){heating=true;heatStart=millis();}
    digitalWrite(cfg::heatPin, heating?HIGH:LOW);
  }
  if(sourcing && millis()-queried>=600 && !readSMU())shut("SMU");
}
bool setPoint(const char *key,float v){
  if(!armed||unsafeReason()||homing||pos!=goal)return false;
  if(cfg::mono && !strcmp(key,"home") && v==1 && !homing && pos==goal){
    if(digitalRead(cfg::homePin)==HIGH)return false;
    releasing=false;homing=true;remaining=cfg::travel;pos=goal=-1;
  }else if(cfg::mono && !strcmp(key,"excitation_nm") && pos>=0 && goal==pos){
    float steps=(v-cfg::homeNm)/cfg::nmPerStep;
    if(!isfinite(steps)||steps<0||steps>cfg::travel)return false;
    goal=lround(steps);
  }else if(cfg::light && !strcmp(key,"light_pct") && v>=0 && v<=cfg::maxLightPct){
    int duty=floor(v*2.55);analogWrite(cfg::lightPin,duty);light=duty*100.0/255;
  }else if(cfg::supply && !strcmp(key,"supply_on") && (v==0||v==1)){
    power=v==1;digitalWrite(cfg::supplyPin,power?HIGH:LOW);
  }else if(cfg::heater && !strcmp(key,"temperature_C") && v>=cfg::minTargetC && v<=cfg::maxTargetC){
    target=v;
  }else if(cfg::magnet && !strcmp(key,"coil_A") && v>=0 && v<=cfg::maxCoilA){
    int duty=floor(255.0*v/cfg::fullScaleA);analogWrite(cfg::coilPin,duty);coil=duty*cfg::fullScaleA/255;
  }else if(cfg::smu && (!strcmp(key,"voltage_V")||(!strcmp(key,"field_V_cm")&&cfg::gapCm>0))){
    if(!strcmp(key,"field_V_cm"))v*=cfg::gapCm;
    if(!isfinite(v)||fabs(v)>cfg::maxVolt)return false;
    if(v==0){meter.println(F(":OUTP OFF"));sourcing=false;measuredV=current=NAN;}
    else{
      meter.print(cfg::model==2400?F(":SOUR:VOLT:LEV "):F(":SOUR:VOLT "));meter.println(v,6);
      meter.println(F(":OUTP ON"));sourcing=true;
      if(!readSMU())return false;
    }
    demandV=v;
  }else return false;
  return true;
}

void field(float v){
  Serial.write(' ');
  if(isfinite(v))Serial.print(v,9);else Serial.write('-');
}
void report(){
  unsigned long now=millis();
  Serial.print(F("S2 "));Serial.print(armed?1:0);Serial.write(' ');Serial.print(fault);
  field(rt);field(jt);field(feedback());field(target);field(cfg::heater?heating:NAN);
  field(cfg::light?light:NAN);field(cfg::supply?power:NAN);
  field(cfg::smu?demandV:NAN);field(measuredV);field(current);
  field(cfg::gapCm>0?measuredV/cfg::gapCm:NAN);field(cfg::magnet?coil:NAN);field(bz);
  field(pos>=0?cfg::homeNm+pos*cfg::nmPerStep:NAN);
  field(cfg::mono?(homing?2:(goal!=pos?1:0)):NAN);
  field(cfg::smu?cfg::model:NAN);
  // Time tags are conversion completion ticks, not exposure timestamps.
  unsigned long tags[]={sampleId,now,rtAt,tcAt,hallAt,queried,cfg::useTC?tcAt:rtAt};
  for(byte i=0;i<7;i++){Serial.write(' ');Serial.print(tags[i]);}
  Serial.println();
}
void handleLine(){
  if(!strcmp(frame,"ID?")){
    shut("OK");Serial.print(F("SL2 LAB_AVR "));
    Serial.print(cfg::light+2*cfg::heater+4*cfg::supply+8*cfg::smu+16*(cfg::smu&&cfg::gapCm>0)+32*cfg::magnet+192*cfg::mono);Serial.println(F(" TIME1"));
    return;
  }
  // Host acquisition polling may never keep an armed controller alive.
  if(!strcmp(frame,"POLL")){regulate();report();return;}
  if(!strcmp(frame,"OFF"))shut("OK");
  else if(!strcmp(frame,"ARM")&&!armed){
    const char *failure=unsafeReason();
    if(failure)shut(failure);
    else if(cfg::smu&&!prepareSMU())shut("SMU");
    else if(unsafeReason())shut("PERMIT");
    else {armed=true;started=millis();fault="OK";digitalWrite(cfg::enablePin,HIGH);}
  }else if(!strncmp(frame,"SET ",4)){
    char *key=strtok(frame+4," ");
    char *arg=strtok(nullptr," ");
    float value;
    if(!key||!number(arg,value)||strtok(nullptr," ")||!setPoint(key,value))shut("REJECT");
  }else if(strcmp(frame,"READ"))shut("COMMAND");
  heartbeat=millis();
  regulate();
  report();
}
void outputLow(byte pin){digitalWrite(pin,LOW);pinMode(pin,OUTPUT);}
void setup(){
  MCUSR=0;wdt_disable();
  if(cfg::enabled){outputLow(cfg::enablePin);pinMode(cfg::permitPin,INPUT_PULLUP);}
  if(cfg::mono){outputLow(cfg::stepPin);outputLow(cfg::dirPin);pinMode(cfg::homePin,INPUT_PULLUP);}
  if(cfg::light)outputLow(cfg::lightPin);
  if(cfg::heater)outputLow(cfg::heatPin);
  if(cfg::supply)outputLow(cfg::supplyPin);
  if(cfg::magnet)outputLow(cfg::coilPin);
  Serial.begin(115200);
  if(cfg::smu)meter.begin(9600);
  digitalWrite(cfg::rtdCS,HIGH);pinMode(cfg::rtdCS,OUTPUT);
  digitalWrite(cfg::tcCS,HIGH);pinMode(cfg::tcCS,OUTPUT);
  if(cfg::rtd)pt.begin(cfg::wires);
  if(cfg::thermocouple){tcOK=tc.begin();tc.setThermocoupleType(cfg::tcType);}
  if(cfg::hall){Wire.begin();Wire.setWireTimeout(20000,true);hallOK=hallProbe.begin()==1;}
  wdt_enable(WDTO_2S);
  sample();
}
void loop(){
  wdt_reset();
  regulate();
  if(millis()-sampled>=450)sample();
  regulate();
  moveAxis();
  while(Serial.available()){
    char c=Serial.read();
    if(c=='\n'){
      if(discard){shut("FRAME");report();}
      else{frame[used]=0;handleLine();}
      used=0;discard=false;break;
    }
    if(c=='\r')continue;
    if(c<32||c>126||used>=sizeof(frame)-1){discard=true;shut("FRAME");}
    if(!discard)frame[used++]=c;
  }
}