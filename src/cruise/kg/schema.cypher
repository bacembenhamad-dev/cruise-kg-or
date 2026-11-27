// Graph schema: one uniqueness constraint per node key, point indexes for spatial lookups.
// Every statement is idempotent (IF NOT EXISTS).

CREATE CONSTRAINT ship_imo IF NOT EXISTS FOR (n:Ship) REQUIRE n.imo IS UNIQUE;
CREATE CONSTRAINT port_id IF NOT EXISTS FOR (n:Port) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT port_constraint_id IF NOT EXISTS FOR (n:PortConstraint) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT regulation_id IF NOT EXISTS FOR (n:Regulation) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT regulatory_zone_id IF NOT EXISTS FOR (n:RegulatoryZone) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT weather_zone_id IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT route_id IF NOT EXISTS FOR (n:Route) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT leg_id IF NOT EXISTS FOR (n:Leg) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT waypoint_id IF NOT EXISTS FOR (n:Waypoint) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT scenario_id IF NOT EXISTS FOR (n:Scenario) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT situation_id IF NOT EXISTS FOR (n:Situation) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT measure_id IF NOT EXISTS FOR (n:Measure) REQUIRE n.id IS UNIQUE;

CREATE POINT INDEX port_location IF NOT EXISTS FOR (n:Port) ON (n.location);
CREATE POINT INDEX waypoint_location IF NOT EXISTS FOR (n:Waypoint) ON (n.location);
