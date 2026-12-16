import assert from 'node:assert/strict'
import test from 'node:test'
import {deadlineInfo, eventType, fmtDateShort, foodDrinkLabel, sourceText} from '../web/src/lib/format.ts'

const NOW = Date.parse('2026-12-15T10:00:00+05:30')
const base = {id: 'x', title: 'T', url: '', source: 'devfolio', start: null, end: null, reg_deadline: null,
  mode: 'offline', kind: 'hackathon', office: false, filling: false, sold_out: false, archived: false}
const ev = patch => ({...base, ...patch})

test('card dates are compact IST ranges', () => {
  assert.equal(fmtDateShort(ev({start: '2026-12-19T09:00:00+05:30', end: '2026-12-20T18:00:00+05:30'})), 'Dec 19 – 20, 2026')
  assert.equal(fmtDateShort(ev({start: '2026-12-30T09:00:00+05:30', end: '2027-01-02T18:00:00+05:30'})), 'Dec 30, 2026 – Jan 2, 2027')
  assert.equal(fmtDateShort(ev({start: '2026-12-19T23:30:00+05:30'})), 'Dec 19, 2026')
  assert.equal(fmtDateShort(ev({reg_deadline: '2027-01-05T12:00:00+05:30'})), 'Apply by Jan 5, 2027')
  assert.equal(fmtDateShort(ev({})), 'Date TBA')
})

test('deadline line comes only from real fields and flags urgency', () => {
  const start = '2026-12-30T09:00:00+05:30'
  assert.deepEqual(deadlineInfo(ev({start, reg_deadline: '2026-12-15T23:59:00+05:30'}), NOW, 72),
    {text: 'Closes today, 11:59 PM', urgent: true})
  assert.deepEqual(deadlineInfo(ev({start, reg_deadline: '2026-12-16T23:59:00+05:30'}), NOW, 72),
    {text: 'Closes tomorrow, 11:59 PM', urgent: true})
  assert.deepEqual(deadlineInfo(ev({start, reg_deadline: '2026-12-18T09:00:00+05:30'}), NOW, 72),
    {text: 'Closes in 3 days (Dec 18)', urgent: true})
  assert.deepEqual(deadlineInfo(ev({start, reg_deadline: '2026-12-26T09:00:00+05:30'}), NOW, 72),
    {text: 'Closes Dec 26, 2026', urgent: false})
  assert.deepEqual(deadlineInfo(ev({start, reg_deadline: '2026-12-10T09:00:00+05:30'}), NOW, 72),
    {text: 'Registration closed', urgent: false})
  assert.deepEqual(deadlineInfo(ev({start: '2027-02-01T09:00:00+05:30'}), NOW, 72), {text: '', urgent: false})
  assert.deepEqual(deadlineInfo(ev({start: '2026-12-18T09:00:00+05:30'}), NOW, 72), {text: 'Starts in 2d', urgent: false})
  assert.deepEqual(deadlineInfo(ev({start, filling: true}), NOW, 72), {text: 'Filling fast', urgent: true})
  assert.equal(deadlineInfo(ev({start: '2026-12-01T09:00:00+05:30', end: '2026-12-02T09:00:00+05:30'}), NOW, 72).text, 'Ended Dec 2, 2026')
  assert.equal(deadlineInfo(ev({end: '2026-12-20T23:59:00+05:30', reg_deadline: '2026-12-05T23:59:00+05:30'}), NOW, 72).text, 'Registration closed')
})

test('type and source labels', () => {
  assert.equal(eventType(ev({office: true})), 'office')
  assert.equal(eventType(ev({kind: 'volunteer'})), 'volunteer')
  assert.equal(eventType(ev({kind: 'event'})), 'meetup')
  assert.equal(eventType(ev({})), 'hackathon')
  assert.equal(sourceText(ev({source: 'luma', sources: ['luma', 'meetup']})), 'Luma +1')
  assert.equal(sourceText(ev({source: 'fossunited'})), 'FOSS United')
})

test('foodDrinkLabel names the three categories and hides the rest', () => {
  assert.equal(foodDrinkLabel({ food_drink: 'food' }), 'Food')
  assert.equal(foodDrinkLabel({ food_drink: 'drinks' }), 'Drinks')
  assert.equal(foodDrinkLabel({ food_drink: 'both' }), 'Food / Drinks')
  assert.equal(foodDrinkLabel({ food_drink: '' }), '')
  assert.equal(foodDrinkLabel({}), '')
})
