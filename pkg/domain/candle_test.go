package domain

import (
	"testing"
	"unsafe"
)

func TestCandleMemoryLayout48Bytes(t *testing.T) {
	c := Candle{}
	size := unsafe.Sizeof(c)
	align := unsafe.Alignof(c)

	if size != 48 {
		t.Fatalf("Criterio F1.2 violado: unsafe.Sizeof(Candle) = %d bytes; esperado exactamente 48 bytes", size)
	}
	if align != 8 {
		t.Fatalf("Alineación inválida: unsafe.Alignof(Candle) = %d; esperado 8 bytes", align)
	}
}

func TestCandleValidate(t *testing.T) {
	stepMs := int64(60_000)

	valid := Candle{
		Timestamp: 1600000020000 - (1600000020000 % 60000),
		Open:      100_00000000,
		High:      105_00000000,
		Low:       99_00000000,
		Close:     103_00000000,
		Volume:    5_00000000,
	}
	if err := valid.Validate(stepMs); err != nil {
		t.Fatalf("Vela válida no debería retornar error: %v", err)
	}

	// 1. Off grid timestamp
	offGrid := valid
	offGrid.Timestamp += 15
	if err := offGrid.Validate(stepMs); err == nil {
		t.Fatal("Esperado error por timestamp fuera de grilla")
	}

	// 2. High < Low
	badHL := valid
	badHL.High = 98_00000000
	if err := badHL.Validate(stepMs); err == nil {
		t.Fatal("Esperado error cuando High < Low")
	}

	// 3. High < Open
	badHO := valid
	badHO.High = 99_00000000
	badHO.Open = 100_00000000
	if err := badHO.Validate(stepMs); err == nil {
		t.Fatal("Esperado error cuando High < Open")
	}

	// 4. Low > Close
	badLC := valid
	badLC.Low = 104_00000000
	badLC.Close = 103_00000000
	if err := badLC.Validate(stepMs); err == nil {
		t.Fatal("Esperado error cuando Low > Close")
	}

	// 5. Low <= 0
	badZero := valid
	badZero.Low = 0
	if err := badZero.Validate(stepMs); err == nil {
		t.Fatal("Esperado error cuando Low <= 0")
	}

	// 6. Volume < 0
	badVol := valid
	badVol.Volume = -1
	if err := badVol.Validate(stepMs); err == nil {
		t.Fatal("Esperado error cuando Volume < 0")
	}
}

func TestCandleCloseTimeAndBullish(t *testing.T) {
	c1 := Candle{
		Timestamp: 1600000020000 - (1600000020000 % 60000),
		Open:      100_00000000,
		Close:     105_00000000,
	}
	if !c1.IsBullish() {
		t.Fatal("c1 debería ser alcista (Close >= Open)")
	}
	if c1.CloseTime(60_000) != c1.Timestamp+60_000 {
		t.Fatalf("CloseTime incorrecto: %d", c1.CloseTime(60_000))
	}

	c2 := Candle{
		Timestamp: c1.Timestamp,
		Open:      105_00000000,
		Close:     100_00000000,
	}
	if c2.IsBullish() {
		t.Fatal("c2 debería ser bajista (Close < Open)")
	}
}

func TestCandleEdgeCases(t *testing.T) {
	stepMs := int64(60_000)

	// Caso Borde 1: Vela plana / Doji (Open == High == Low == Close) con Volume == 0
	flat := Candle{
		Timestamp: 1600000020000 - (1600000020000 % 60000),
		Open:      100_00000000,
		High:      100_00000000,
		Low:       100_00000000,
		Close:     100_00000000,
		Volume:    0,
	}
	if err := flat.Validate(stepMs); err != nil {
		t.Fatalf("Vela plana / doji con volumen 0 debe ser válida: %v", err)
	}
	if !flat.IsBullish() {
		t.Fatal("Doji con Open == Close debe considerarse alcista por definición (Close >= Open)")
	}

	// Caso Borde 2: stepMs <= 0 debe retornar error
	if err := flat.Validate(0); err == nil {
		t.Fatal("Validate con stepMs=0 debe retornar error")
	}
	if err := flat.Validate(-60000); err == nil {
		t.Fatal("Validate con stepMs negativo debe retornar error")
	}

	// Caso Borde 3: Timestamps en límites extremos de época
	tooOld := flat
	tooOld.Timestamp = 1000000000000 // pre-2017
	if err := tooOld.Validate(stepMs); err == nil {
		t.Fatal("Validate con timestamp previo a 2017 debe retornar error")
	}

	tooFuture := flat
	tooFuture.Timestamp = 4200000000000 // año 2100+
	if err := tooFuture.Validate(stepMs); err == nil {
		t.Fatal("Validate con timestamp lejano debe retornar error")
	}

	// Caso Borde 4: Accesores tipados de dominio
	if flat.OpenPrice().Raw() != 100_00000000 {
		t.Fatalf("OpenPrice incorrecto: %d", flat.OpenPrice().Raw())
	}
	if flat.VolumeQty().Raw() != 0 {
		t.Fatalf("VolumeQty incorrecto: %d", flat.VolumeQty().Raw())
	}
}
