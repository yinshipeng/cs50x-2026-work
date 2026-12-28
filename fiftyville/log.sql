-- Fiftyville investigation log
-- The theft occurred on July 28, 2025 on Humphrey Street. I start by reading
-- the crime scene report to confirm the time and place.

SELECT description
FROM crime_scene_reports
WHERE year = 2025 AND month = 7 AND day = 28 AND street = 'Humphrey Street';

-- The report says the CS50 duck was stolen at 10:15am at the Humphrey Street
-- bakery. Next I read the interviews conducted that day to find witnesses.

SELECT name, transcript
FROM interviews
WHERE year = 2025 AND month = 7 AND day = 28;

-- Three witnesses mention the bakery and give useful clues:
-- Ruth: within ten minutes of the theft the thief drove out of the bakery lot.
-- Eugene: earlier that morning the thief withdrew money from the ATM on Leggett Street.
-- Raymond: the thief made a phone call lasting under a minute, said they would take
-- the earliest flight out of Fiftyville the next day, and asked the listener to buy the ticket.

-- Ruth's clue: cars leaving the bakery parking lot between 10:15 and 10:25.
SELECT b.hour, b.minute, b.activity, b.license_plate, p.name, p.phone_number, p.passport_number
FROM bakery_security_logs AS b
JOIN people AS p ON p.license_plate = b.license_plate
WHERE b.year = 2025 AND b.month = 7 AND b.day = 28
  AND b.hour = 10 AND b.minute BETWEEN 15 AND 25
  AND b.activity = 'exit'
ORDER BY b.minute;

-- Eugene's clue: withdrawals from the ATM on Leggett Street on the morning of July 28.
SELECT p.name, a.transaction_type, a.amount, b.creation_year
FROM atm_transactions AS a
JOIN bank_accounts AS b ON b.account_number = a.account_number
JOIN people AS p ON p.id = b.person_id
WHERE a.year = 2025 AND a.month = 7 AND a.day = 28
  AND a.atm_location = 'Leggett Street';

-- The people who withdrew at that ATM are Benista, Brooke, Bruce, Diana, Iman,
-- Kenny, Luca and Taylor. Intersecting with the bakery exit list leaves
-- Bruce, Diana, Iman and Luca as possible thieves.

-- Raymond's clue: phone calls on July 28 lasting less than one minute.
SELECT id, caller, receiver, duration
FROM phone_calls
WHERE year = 2025 AND month = 7 AND day = 28 AND duration < 60
ORDER BY duration;

-- Of the remaining car/ATM suspects, only Bruce and Diana made a short call:
-- Bruce called (375) 555-8161 for 45 seconds, Diana called (725) 555-3243 for 49 seconds.
-- Iman and Luca made no such call, so they are cleared.

-- Check which airports serve Fiftyville and where the earliest flight out goes.
SELECT *
FROM airports
WHERE city = 'Fiftyville';

-- List flights leaving Fiftyville on July 29, 2025, earliest first.
SELECT f.id, f.hour, f.minute, o.city AS origin, d.city AS destination
FROM flights AS f
JOIN airports AS o ON o.id = f.origin_airport_id
JOIN airports AS d ON d.id = f.destination_airport_id
WHERE f.year = 2025 AND f.month = 7 AND f.day = 29
  AND o.city = 'Fiftyville'
ORDER BY f.hour, f.minute;

-- The earliest flight is flight 36 at 8:20am to New York City. Now check its passengers.
SELECT p.name, p.passport_number, ps.seat
FROM passengers AS ps
JOIN people AS p ON p.passport_number = ps.passport_number
WHERE ps.flight_id = 36;

-- The passenger list includes Bruce but not Diana. Therefore the thief is Bruce.
-- New York City is the city he escaped to.

-- Identify the person Bruce called on the short call on July 28 (receiver (375) 555-8161).
SELECT *
FROM people
WHERE phone_number = '(375) 555-8161';

-- The receiver is Robin, who has no passport of their own in the database and was
-- asked to purchase the ticket. Robin is the accomplice.

-- Final answer:
-- Thief: Bruce
-- City escaped to: New York City
-- Accomplice: Robin
