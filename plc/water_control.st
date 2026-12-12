PROGRAM WaterControl
VAR
    Level AT %IW0 : UINT;
    Pressure AT %IW1 : UINT;
    Flow AT %IW2 : UINT;
    SensorValid AT %IX0.0 : BOOL;
    Pump AT %QX0.0 : BOOL := FALSE;
    Valve AT %QX0.1 : BOOL := FALSE;
    Alarm AT %QX0.2 : BOOL := FALSE;
END_VAR

Alarm := NOT SensorValid OR (Pressure > 500);
Valve := NOT Alarm;

IF Alarm OR (Level >= 800) THEN
    Pump := FALSE;
ELSIF Level < 300 THEN
    Pump := TRUE;
END_IF;
END_PROGRAM
