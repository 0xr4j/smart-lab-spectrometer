#pragma once
// Classic Uno/Nano ATmega328P. Shipping build reads probes only. No outputs enabled.
namespace cfg {
constexpr bool rtd = true, thermocouple = true, hall = false;
constexpr float nominalOhm = 100, referenceOhm = 430;
constexpr auto wires = MAX31865_3WIRE;
constexpr auto tcType = MAX31856_TCTYPE_K;
constexpr bool useTC = false; // false selects RTD for heater feedback
constexpr bool commissioned = false;
constexpr bool light = false, heater = false, supply = false;
constexpr bool smu = false, magnet = false;
// Replace disabled limits only after equipment-specific validation.
constexpr float maxLightPct = 0, minTargetC = 0, maxTargetC = 0;
constexpr float tripC = 0, deadbandC = 0, maxContinuousHeatSeconds = 0;
constexpr float maxVolt = 0, complianceA = 0, gapCm = 0;
constexpr float maxCoilA = 0, fullScaleA = 0, maxAbsBz_mT = 0;
constexpr unsigned long maxSessionMs = 0;
constexpr byte lightPin=5, heatPin=A0, supplyPin=A1, coilPin=6, enablePin=7, permitPin=4;
constexpr byte rtdCS=9, tcCS=10;
constexpr int model=2400; // 2400 RS232 or 2450 native SCPI via UART to TCP gateway
constexpr bool mono=false;
constexpr byte stepPin=A2, dirPin=A3, homePin=8;
constexpr long travel=0, releaseBudget=0;
constexpr float homeNm=0, nmPerStep=0;
constexpr unsigned long stepUs=0;
static_assert(!mono || (releaseBudget>0 && releaseBudget<travel && travel>0 && travel<1000000 && homeNm>0 && nmPerStep>0 && stepUs>=1000),"Calibrate travel before enabling");
static_assert(model==2400 || model==2450,"Unknown model");
constexpr bool enabled=mono||light||heater||supply||smu||magnet;
static_assert(!enabled || (commissioned && maxSessionMs>0), "Commission before enabling outputs");
static_assert(!light || (maxLightPct>0 && maxLightPct<=100), "Check light driver limits");
static_assert(!heater || ((useTC?thermocouple:rtd) && minTargetC>=-200 && tripC<=800 && tripC>maxTargetC && maxTargetC>minTargetC && deadbandC>0 && maxContinuousHeatSeconds>0), "Check temperature limits");
static_assert(!smu || (maxVolt>0 && complianceA>0), "Check SMU source and compliance limits");
static_assert(!magnet || (hall && maxCoilA>0 && fullScaleA>=maxCoilA && maxAbsBz_mT>0), "Check current driver and Hall probe");
}