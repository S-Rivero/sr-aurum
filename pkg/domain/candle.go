package domain

import (
	"errors"
	"fmt"
)

type Candle struct {
	Timestamp int64
	Open      int64
	High      int64
	Low       int64
	Close     int64
	Volume    int64
}

func (c Candle) OpenPrice() Price {
	return Price(c.Open)
}

func (c Candle) HighPrice() Price {
	return Price(c.High)
}

func (c Candle) LowPrice() Price {
	return Price(c.Low)
}

func (c Candle) ClosePrice() Price {
	return Price(c.Close)
}

func (c Candle) VolumeQty() Qty {
	return Qty(c.Volume)
}

func (c Candle) Validate(stepMs int64) error {
	if stepMs <= 0 {
		return errors.New("stepMs must be positive")
	}

	if c.Timestamp < 1500000000000 || c.Timestamp >= 4102444800000 {
		return fmt.Errorf("timestamp out of range: %d", c.Timestamp)
	}

	if c.Timestamp%stepMs != 0 {
		return fmt.Errorf("timestamp %d not aligned with %dms timeframe", c.Timestamp, stepMs)
	}

	if c.Low <= 0 {
		return fmt.Errorf("low price %d must be greater than zero", c.Low)
	}

	if c.High < c.Low {
		return fmt.Errorf("high price %d must be greater than or equal to low price %d", c.High, c.Low)
	}

	if c.High < c.Open {
		return fmt.Errorf("high price %d must be greater than or equal to open price %d", c.High, c.Open)
	}

	if c.High < c.Close {
		return fmt.Errorf("high price %d must be greater than or equal to close price %d", c.High, c.Close)
	}

	if c.Low > c.Open {
		return fmt.Errorf("low price %d must be less than or equal to open price %d", c.Low, c.Open)
	}

	if c.Low > c.Close {
		return fmt.Errorf("low price %d must be less than or equal to close price %d", c.Low, c.Close)
	}

	if c.Volume < 0 {
		return fmt.Errorf("volume %d must be non-negative", c.Volume)
	}

	return nil
}

func (c Candle) CloseTime(stepMs int64) int64 {
	return c.Timestamp + stepMs
}

func (c Candle) IsBullish() bool {
	return c.Close >= c.Open
}

type FundingEvent struct {
	Venue         VenueType
	Symbol        Symbol
	FundingTimeMs int64
	Rate          Rate
	MarkPrice     int64
	HasMarkPrice  bool
}

type QuarantinedCandle struct {
	Venue           VenueType
	Symbol          Symbol
	TsMs            int64
	Dataset         string
	Filename        string
	RowNum          int64
	Reason          string
	RawRow          string
	QuarantinedAtMs int64
}
