import { describe, expect, it } from 'vitest'
import { addMonthsISO, countdownLabel, daysBetween, formatDate, formatINR, formatPercent, initials } from './format'

describe('formatINR', () => {
  it('uses Indian digit grouping below one lakh', () => {
    expect(formatINR(25000)).toBe('₹25,000')
    expect(formatINR(999)).toBe('₹999')
  })

  it('shows lakhs and crores compactly', () => {
    expect(formatINR(4_20_000)).toBe('₹4.2 L')
    expect(formatINR(12_50_00_000)).toBe('₹12.5 Cr')
    expect(formatINR(1_00_00_000)).toBe('₹1 Cr')
    expect(formatINR(1_650_000_000)).toBe('₹165 Cr')
  })

  it('shows full Indian grouping on request', () => {
    expect(formatINR(1_25_000, { style: 'full' })).toBe('₹1,25,000')
    expect(formatINR(1_25_00_000, { style: 'full' })).toBe('₹1,25,00,000')
  })

  it('handles signs, strings and empty values', () => {
    expect(formatINR(-25000)).toBe('−₹25,000')
    expect(formatINR(25000, { signed: true })).toBe('+₹25,000')
    expect(formatINR('346300000')).toBe('₹34.6 Cr')
    expect(formatINR(null)).toBe('–')
    expect(formatINR('abc')).toBe('–')
  })
})

describe('dates', () => {
  it('formats ISO dates as day month year', () => {
    expect(formatDate('2026-12-18')).toBe('18 Dec 2026')
    expect(formatDate('2027-01-01')).toBe('1 Jan 2027')
  })

  it('counts days across a year boundary', () => {
    expect(daysBetween('2026-12-18', '2027-01-01')).toBe(14)
    expect(daysBetween('2026-12-18', '2026-12-18')).toBe(0)
  })

  it('adds months like the backend, clamping to the end of shorter months', () => {
    expect(addMonthsISO('2026-12-18', 6)).toBe('2027-06-18')
    expect(addMonthsISO('2027-01-31', 1)).toBe('2027-02-28')
    expect(addMonthsISO('2026-12-18', 12)).toBe('2027-12-18')
  })

  it('writes countdown chip copy', () => {
    expect(countdownLabel('2026-12-18', '2026-12-31')).toBe('13 days left')
    expect(countdownLabel('2026-12-18', '2026-12-19')).toBe('1 day left')
    expect(countdownLabel('2026-12-18', '2026-12-18')).toBe('Expires today')
    expect(countdownLabel('2027-01-01', '2026-12-30')).toBe('Overdue by 2 days')
  })
})

describe('misc', () => {
  it('formats percents with one decimal', () => {
    expect(formatPercent(84.04)).toBe('84.0%')
  })
  it('takes two initials', () => {
    expect(initials('Arjun Menon')).toBe('AM')
    expect(initials('Meena')).toBe('M')
  })
})
