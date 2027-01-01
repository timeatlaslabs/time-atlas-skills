# Background for tasks on Time Atlas data

Facts for reading the user's health data, checked against the web on
2026-12-30. Use them as they are: do not search the web for these definitions.
Search only for what is missing here and the task needs. The sources are at the
end, for when the result should link to one.

## Reading health data

- First find out which device or app a number comes from, and in which unit. If
  the record does not say, tell the user so when it matters. Do not guess.
- Scores and HRV are personal. Compare the user with their own baseline, not
  with other people, and trust trends over weeks more than single days.
- Do not mix sources in one series or average. Oura and Apple Watch measure
  HRV and resting heart rate differently, as told below.
- A missing day is not a zero: the device may not have been worn or charged.
- A correlation in one person's data is not a cause. These are wellness
  metrics: do not diagnose.

## Oura

### Scores

Readiness, Sleep and Activity, and their contributors, are on a scale of 0-100:

| Score | Oura's label |
| --- | --- |
| 85-100 | Optimal |
| 70-84 | Good |
| 60-69 | Fair |
| 0-59 | Pay attention |

A contributor's value is a score too, not a measurement: a resting heart rate
contributor of 80 is not 80 bpm, and an HRV balance of 80 is not 80 ms.

### Readiness

How recovered the user is, from sleep, body signals and overnight recovery.
Higher is better. Oura changed it in **December 2026** (it does not give the
day). It now has ten contributors:

- Recovery
  - HRV balance: average HRV of the past few weeks, the last days weighing
    more, against the longer-term baseline.
  - Resting heart rate: the lowest of the night against the long-term average.
    3-5 bpm above, or 10-15 bpm below, the usual can lower the score.
  - Time in recovery state, before called Recovery index: time asleep after
    the heart rate reached its lowest. Six hours or more is good.
- Sleep
  - Total sleep: against the user's baseline.
  - Restorative sleep: deep and REM sleep, against what is typical for the age.
  - Time awake: during the sleep period.
  - Sleep fragmentation: how often sleep is interrupted, against the baseline.
- Body balance
  - Body temperature: of the night, against the long-term average. It can only
    lower the score.
  - Respiratory rate: average breaths per minute of the night.
  - Nighttime breathing: how steady the breathing is.

Previous day activity, Activity balance, Sleep balance and Sleep regularity are
no longer contributors, but older data, and data from Oura's API, can have
them. A shift in Readiness around December 2026 may come from the new method:
say so if a comparison goes across it.

Oura's "long-term" is about the past two months. A new user's baselines take up
to two weeks.

### Sleep

How well the user slept: quality and amount. Seven contributors:

- Total sleep: light, REM and deep sleep, with naps. Most adults need 7-9 h.
- Efficiency: share of the time in bed spent asleep. 85% is good for most.
- Restfulness: wake-ups, movement and getting out of bed.
- REM sleep: around 1.5 h is optimal.
- Deep sleep: adults average 15-20% of sleep, or 1-1.5 h.
- Latency: time to fall asleep, ideally 15-20 min. Under 5 min can be a sign
  of overtiredness.
- Timing: the midpoint of sleep is ideally between midnight and 3 am, with
  regard to the user's chronotype.

Sleep Score, a score, is not the same as sleep duration, in hours. Oura counts
sleep from 6 pm to 6 pm the next day, so a night belongs to the day the user
wakes up.

### Activity

How the user balances movement, training and rest. It is not a step count.
Six contributors:

- Stay active: inactive time of the past 24 h, without sleep and rest. 5-8 h
  or less is good.
- Move every hour: avoiding long still periods.
- Meet daily goals: over the past 7 days. Meeting them on 6-7 is optimal.
- Training frequency: medium and high intensity activity in the past 7 days.
  3-4 times is good.
- Training volume: the same, as an amount. 2,000 MET minutes a week gives full
  points; below 750 the score may fall.
- Recovery time: easy days. 1-2 a week is good.

As recovery time counts, a lot of training can lower the score.

### Stress

Three different metrics. Do not confuse them. All measure the body's
physiological response, not feelings: it can differ from how the user felt.
They cannot tell mental stress from physical, such as illness, caffeine or the
time after a workout, and not all stress is bad.

- **Daytime Stress**: from heart rate, HRV, motion and body temperature, every
  15 minutes while awake and fairly still. Compared with the user's own
  baseline, there are no fixed limits. The zones, from highest stress:
  Stressed, Engaged, Relaxed, Restored. There is no data during sleep, movement
  and workouts: these gaps are not calm time.
  - A day's data can have the time in high stress (`stress_high`) and in high
    recovery (`recovery_high`), which are **seconds** in Oura's API: the zones
    Stressed and Restored in the app, by all appearances. The rest of the day
    is in between or not measured, so they do not add up to the waking hours.
  - `day_summary` is `restored`, `normal` or `stressful`. Oura does not tell
    how it is decided.
- **Resilience**: how well the user withstands stress and recovers, over the
  past 14 days. Levels, from lowest: Limited, Adequate, Solid, Strong,
  Exceptional. From daytime stress load, daytime recovery and nighttime
  recovery. It moves slowly, 2-3 times a month on average: one bad night
  hardly matters.
- **Cumulative Stress**: strain built up over the past 31 days, updated once a
  week: low, moderate or high. From sleep continuity, heart stress-response,
  sleep micromotions, temperature regulation and activity impact.

### Oura's body signals

- **HRV**: rMSSD in milliseconds, measured only during sleep. The night's value
  is the average of all 5-minute samples. Higher than the user's usual often
  goes with good recovery; lower with strain, illness, alcohol or poor sleep.
  Typical values go from under 20 to over 200 ms.
- **Resting heart rate**: during sleep. There is an average and a lowest of the
  night: say which one it is.
- **Body temperature**: of the skin, shown as a deviation from the baseline in
  degrees, not as the core temperature.
- **Respiratory rate**: during sleep. 12-20 breaths per minute is normal, and it
  usually changes by only 1-2 from night to night.

## Apple Health

### HRV

- What Apple Health has long had as Heart Rate Variability is **SDNN**, in
  milliseconds (`heartRateVariabilitySDNN`): the standard deviation of the
  times between normal heartbeats.
- Apple Watch takes the samples in the background, day and night, when the user
  is still, and during a Breathe session. By default it tries every 4 hours,
  every 2 hours with irregular rhythm notifications on, and every 15 minutes
  with AFib History on. This is as of Apple's paper of November 2024: newer
  watches may measure more often.
- So a day can have few samples, at varying times. A single one says little.
  Compare averages or medians over weeks, and prefer the same time of day, such
  as the night. Slow breathing raises SDNN, so Breathe sessions stand out. A
  change of watch or settings can change the values without any change in the
  user.
- With AFib or many extra beats, SDNN can be high for that reason, and is not a
  sign of recovery.
- **Recovery HRV** is new in 2026, on Apple Watch Series 12 and Ultra 4. Apple
  Health also got a second type with iOS 27, `heartRateVariabilityRMSSD`.
  Recovery HRV is reported to be RMSSD, but Apple's documentation does not say
  so, or what writes to the new type. If the record does not say which HRV it
  has, say that it is not known.

### Apple's resting heart rate

An estimate of the lowest heart rate at rest **while awake**, one a day. Time
asleep is left out, so it is usually higher than Oura's, which is from sleep.

## Oura and Apple HRV are not comparable

| | Oura | Apple Health HRV |
| --- | --- | --- |
| Formula | rMSSD | SDNN |
| When | the whole sleep | now and then, day and night |
| Value of a day | average of 5-minute samples | depends on the samples |

There is no reliable conversion. Show them apart, and compare only the
direction of each with its own baseline. Oura does not list HRV among what it
writes to Apple Health, so HRV there is most likely from Apple Watch or another
app. Oura does write sleep, heart rate, steps, workouts and respiratory rate
there: look out for the same thing counted twice.

## Sources

- Oura Readiness: https://support.ouraring.com/hc/en-us/articles/360025589793-Readiness-Score
  and https://support.ouraring.com/hc/en-us/articles/360057791533-Readiness-Contributors
- Oura Sleep: https://support.ouraring.com/hc/en-us/articles/360025445574-Sleep-Score
  and https://support.ouraring.com/hc/en-us/articles/360057792293-Sleep-Contributors
- Oura Activity: https://support.ouraring.com/hc/en-us/articles/360055901214-Activity-Contributors
- Oura Daytime Stress: https://support.ouraring.com/hc/en-us/articles/21205822135315-Daytime-Stress
- Oura Resilience: https://support.ouraring.com/hc/en-us/articles/25358829055251-Resilience
- Oura Cumulative Stress: https://support.ouraring.com/hc/en-us/articles/45979919957395-Cumulative-Stress
- Oura HRV: https://support.ouraring.com/hc/en-us/articles/360025441974-Heart-Rate-Variability
- Oura resting heart rate: https://support.ouraring.com/hc/en-us/articles/360025588793-Resting-Heart-Rate
- Oura API: https://cloud.ouraring.com/v2/docs
- Oura and Apple Health: https://support.ouraring.com/hc/en-us/articles/360025438734-Apple-Health-Integration
- Apple HRV: https://developer.apple.com/documentation/healthkit/hkquantitytypeidentifier/heartratevariabilitysdnn
- Apple's paper on heart rate and HRV: https://www.apple.com/health/pdf/Heart_Rate_Calorimetry_Activity_on_Apple_Watch_November_2024.pdf
- Apple Recovery HRV: https://support.apple.com/en-us/120277
