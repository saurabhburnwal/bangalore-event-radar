import assert from 'node:assert/strict'
import test from 'node:test'
import {deadlineInfo, eventType, feeLabel, fmtDateShort, foodDrinkLabel, groupDiscoverByDay, sourceText} from '../web/src/lib/format.ts'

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

test('groupDiscoverByDay orders office visits, then in-person, then online within each day', () => {
  const day1 = '2026-12-20T10:00:00+05:30'
  const day2 = '2026-12-21T10:00:00+05:30'
  const items = [
    ev({ id: 'on1', mode: 'online', start: day1 }),
    ev({ id: 'hy1', mode: 'hybrid', start: day1 }),
    ev({ id: 'off1', mode: 'offline', start: day1 }),
    ev({ id: 'go1', mode: 'offline', office: true, start: day1 }),
    ev({ id: 'on2', mode: 'online', start: day2 }),
    ev({ id: 'go2', mode: 'offline', office: true, start: day2 }),
    ev({ id: 'on-tba', mode: 'online', start: null }),
    ev({ id: 'off-tba', mode: 'offline', start: null }),
  ]
  const groups = groupDiscoverByDay(items, false)
  assert.deepEqual(
    groups.map(g => [g.key, g.items.map(i => i.id)]),
    [
      ['2026-12-20', ['go1', 'hy1', 'off1', 'on1']],
      ['2026-12-21', ['go2', 'on2']],
      ['tba', ['off-tba', 'on-tba']],
    ],
  )
})

test('events with food, a prize pool or an internship come first within a day', () => {
  const start = '2026-12-20T10:00:00+05:30'
  const items = [
    ev({ id: 'office-plain', office: true, start, prize_inr: 0 }),
    ev({ id: 'drinks-only', start, prize_inr: 0, food_drink: 'drinks' }),
    ev({ id: 'online-prize', mode: 'online', start, prize_inr: 5000 }),
    ev({ id: 'food', start, prize_inr: 0, food_drink: 'food' }),
    ev({ id: 'online-ppo', mode: 'online', start, prize_inr: 0, ppi: true }),
    ev({ id: 'office-both', office: true, start, prize_inr: 0, food_drink: 'both' }),
    ev({ id: 'online-plain', mode: 'online', start, prize_inr: 0 }),
  ]
  assert.deepEqual(groupDiscoverByDay(items)[0].items.map(i => i.id),
    ['online-ppo', 'online-prize', 'office-both', 'food', 'office-plain', 'drinks-only', 'online-plain'])
})

test('internship/PPO outranks prize pool, which outranks food, alone or combined', () => {
  const start = '2026-12-20T10:00:00+05:30'
  const it = (id, patch) => ev({ id, start, prize_inr: 0, ...patch })
  const items = [
    it('none', { office: true, fee: '₹500' }),
    it('food', { food_drink: 'food', office: true }),
    it('prize', { prize_inr: 900000 }),
    it('prize-food', { prize_inr: 100, food_drink: 'both' }),
    it('ppo', { ppi: true, mode: 'online' }),
    it('ppo-food', { ppi: true, food_drink: 'food', mode: 'online' }),
    it('perk-offer-prize', { perks: 'Internship Offers from Acme', prize_inr: 100, mode: 'online' }),
    it('all', { ppi: true, prize_inr: 100, food_drink: 'food', mode: 'online' }),
  ]
  assert.deepEqual(groupDiscoverByDay(items)[0].items.map(i => i.id),
    ['all', 'perk-offer-prize', 'ppo-food', 'ppo', 'prize-food', 'prize', 'food', 'none'])
})

test('a fee is mentioned only when the listing has one', () => {
  assert.equal(feeLabel({}), '')
  assert.equal(feeLabel({ fee: '' }), '')
  assert.equal(feeLabel({ fee: '₹500' }), 'Fee ₹500')
  assert.equal(feeLabel({ fee: 'from ₹300' }), 'Fee from ₹300')
  assert.equal(feeLabel({ fee: 'paid' }), 'Paid entry')
})
