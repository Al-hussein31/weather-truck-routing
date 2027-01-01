# Clear Haul: weather-aware truck routing

Enter an origin, a destination, a departure time and a load weight. Clear Haul finds three
truck routes, checks the weather at the time the truck reaches each part of the road, and
recommends one, with the reason.

![Three routes from Los Angeles to Albuquerque, with the recommended one avoiding severe wind](screenshot.png)

In this trip I-40 is the fastest route, but a 42,000 lb load would meet 10 Severe miles on it.
The app recommends I-10 and I-17 and says it costs 50 minutes.

## Run it

You need Python 3.12+ with [uv](https://docs.astral.sh/uv/), and Node 22+. There are no API keys.

```bash
# Terminal 1
cd backend && uv sync && DJANGO_DEBUG=1 uv run python manage.py runserver

# Terminal 2
cd frontend && npm install && npm run dev     # http://localhost:5173
```

Or as one container, with Django serving the built React app:

```bash
docker build -t clear-haul . && docker run -p 8000:8000 clear-haul     # http://localhost:8000
```

Tests: `uv run pytest` in `backend`, `npm test` in `frontend`. They never touch the network.

## How it works

1. **Routes** (`services/routing.py`). Valhalla's truck profile gives one to three routes. When
   it gives fewer than three, the app finds real highway points either side of the direct line
   and routes through them. A route is offered only if it shares less than 80% of its road with
   the others and takes at most 1.5 times as long as the fastest.
2. **Checkpoints** (`services/planner.py`). One every 10, 25 or 50 miles, plus the destination.
   Each road section keeps its own speed, so an ETA is better than distance over average speed.
3. **Weather** (`services/weather.py`). Hourly forecasts from Open-Meteo, read at each ETA. Wind
   is interpolated to the minute. Rain and snow use the hourly total the truck is driving through.
4. **Risk** (`services/risk.py`). The worst of wind, rain and snow sets the level. Load rules are
   stored as shifted wind bounds, so the checkpoints and the heatmap share the same numbers.
5. **Recommendation** (`planner.rank`). Each rule removes the routes that are clearly worse, in
   the order of the brief: Severe miles, High miles, average risk, then the shortest time.
6. **Heatmap** (`services/corridor.py`, `lib/heat.ts`). The server sends 48 hours of weather for
   a grid along the routes, once. The browser repaints that grid for any moment, so moving the
   slider never waits for the network.

## Choices the brief left open

| Question | What the app does |
|---|---|
| A value exactly on a shared bound, like 0.25 in/hr | Takes the higher level. Exactly 1.00 rain or 3.0 snow stays Severe, because the table says "more than" |
| Wind between the whole numbers, like 34.6 mph | Below 35, so still Moderate |
| Sustained wind or gusts | Sustained wind sets the risk. Gusts are shown on each checkpoint |
| Miles at each level | Each checkpoint stands for the road halfway to its neighbours, so the miles add up to the whole route |
| Where No Travel fits in the ranking | Before Severe. If every route has No Travel miles, the app says so and suggests leaving later |
| Tiny differences in risk | Within 1 mile, or 0.1 of average risk, counts as equal. Otherwise 0.07 less risk could cost two hours of driving |
| Time zones | Departure is local to the origin. Each ETA is local to its checkpoint |

## Limits

- Trips over 800 miles in a straight line use OSRM, which routes cars, because the public truck
  router doesn't accept them. The same happens when the truck router has no answer. The app
  tells the driver each time.
- ETAs are driving time only. They don't include fuel stops or required rest breaks.
- Open-Meteo allows 600 points a minute, 5,000 an hour and 10,000 a day, for non-commercial use.
  A new trip can use up to 550. Repeating a trip within 30 minutes uses the saved forecast. Long trips with close checkpoints share forecasts
  between neighbours, at 0.1 degrees or a little coarser. If the minute limit is reached, the app
  waits and carries on by itself. At the hourly or daily limit, it says so.
- The routing, weather and place services are free public servers. A business would run its own
  or pay for them. Each one is in its own small file, so changing it doesn't affect the rest.

## Services used

[Valhalla](https://valhalla.openstreetmap.de) and [OSRM](https://project-osrm.org) for routes,
[Open-Meteo](https://open-meteo.com) for weather, [Photon](https://photon.komoot.io) for place
search, [OpenFreeMap](https://openfreemap.org) for the map. Map data © OpenStreetMap contributors.
