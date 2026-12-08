"""Smart Campus Assistant MCP server 

Student: Faisal D. Ahmed (20163372)
Unit: ICTPRG553 Create and Develop REST APIs

Primitives:
    Tools:     search_rooms, book_room
    Resources: campus://rooms, campus://rooms/{room_id}
    Prompts:   meeting_planner, study_session_plan

Run with STDIO:  python campus_mcp_server.py --transport stdio
Run with HTTP:   python campus_mcp_server.py --transport http
Render start:    python campus_mcp_server.py --transport http --host 0.0.0.0
"""

import argparse
import json
import os
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError, ResourceError, PromptError
from starlette.responses import PlainTextResponse

DATA_FOLDER = Path(__file__).resolve().parent / "sample_data"
ROOMS_FILE = DATA_FOLDER / "campus_rooms.json"
BOOKINGS_FILE = DATA_FOLDER / "bookings.json"

CAMPUSES = ["East Perth", "Northbridge"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
TIME_SLOTS = ["09:00 to 11:00", "11:00 to 13:00", "13:00 to 15:00", "15:00 to 17:00"]

mcp = FastMCP("Smart Campus Assistant")



def load_json(file_path):
    """Open a JSON file and return the data. Raises a clear error if it fails."""
    if not file_path.exists():
        raise FileNotFoundError(f"Data file is missing: {file_path.name}")
    try:
        with open(file_path, encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError:
        raise ValueError(f"Data file has broken JSON: {file_path.name}")


def save_bookings(bookings):
    """Write the bookings list back to bookings.json."""
    with open(BOOKINGS_FILE, "w", encoding="utf-8") as file:
        json.dump(bookings, file, indent=2)


def find_room(room_id):
    """Return the room dictionary for a room_id, or None if it is not found."""
    rooms = load_json(ROOMS_FILE)
    for room in rooms:
        if room["room_id"] == room_id.strip().upper():
            return room
    return None


def fix_campus_name(campus):
    """Turn 'east perth' into 'East Perth'. Raises an error for unknown campuses."""
    campus = campus.strip().title()
    if campus not in CAMPUSES:
        raise ValueError(f"Unknown campus '{campus}'. Use East Perth or Northbridge.")
    return campus



@mcp.resource("campus://rooms", mime_type="text/markdown")
def room_list() -> str:
    """List every campus room with its campus, seats and if it is available."""
    try:
        rooms = load_json(ROOMS_FILE)
    except (FileNotFoundError, ValueError) as error:
        raise ResourceError(str(error))

    lines = ["# Smart Campus rooms", ""]
    for room in rooms:
        if room["available"]:
            status = "available"
        else:
            status = "not available"
        lines.append(
            f"- {room['room_id']}: {room['name']} ({room['campus']}, "
            f"{room['capacity']} seats, {status})"
        )
    return "\n".join(lines)


@mcp.resource("campus://rooms/{room_id}", mime_type="application/json")
def room_details(room_id: str) -> dict:
    """Read the full details for one room, for example campus://rooms/EP_A338."""
    try:
        room = find_room(room_id)
    except (FileNotFoundError, ValueError) as error:
        raise ResourceError(str(error))

    if room is None:
        raise ResourceError(f"Room '{room_id}' not found. Read campus://rooms for the room IDs.")
    return room



@mcp.tool()
def search_rooms(campus: str = "", min_seats: int = 1, equipment: str = "",
                 available_only: bool = True) -> dict:
    """Search campus rooms that match what the student needs.

    Args:
        campus: East Perth or Northbridge. Leave blank to search both campuses.
        min_seats: Smallest number of seats the room needs (1 to 100).
        equipment: Optional item the room must have, for example Projector.
        available_only: True to only show rooms that can be booked.
    """
    if min_seats < 1 or min_seats > 100:
        raise ToolError("min_seats must be between 1 and 100.")
    if campus.strip() != "":
        try:
            campus = fix_campus_name(campus)
        except ValueError as error:
            raise ToolError(str(error))

    try:
        rooms = load_json(ROOMS_FILE)
    except (FileNotFoundError, ValueError) as error:
        raise ToolError(str(error))

    matches = []
    for room in rooms:
        if campus != "" and room["campus"] != campus:
            continue
        if room["capacity"] < min_seats:
            continue
        if available_only and not room["available"]:
            continue
        if equipment.strip() != "":
            equipment_lower = [item.lower() for item in room["equipment"]]
            if equipment.strip().lower() not in equipment_lower:
                continue
        matches.append(room)

    return {"rooms_found": len(matches), "rooms": matches}


@mcp.tool()
def book_room(room_id: str, student_id: str, student_name: str, day: str,
              time_slot: str, purpose: str) -> dict:
    """Book a campus room for a student and save it to bookings.json.

    Args:
        room_id: Room code, for example EP_A338. Read campus://rooms to see them.
        student_id: Student number with 8 digits, for example 20163372.
        student_name: Full name of the student.
        day: Monday to Friday.
        time_slot: One of 09:00 to 11:00, 11:00 to 13:00, 13:00 to 15:00, 15:00 to 17:00.
        purpose: Short reason for the booking.
    """
    day = day.strip().title()
    time_slot = time_slot.strip()

    if not (student_id.strip().isdigit() and len(student_id.strip()) == 8):
        raise ToolError("student_id must be 8 digits, for example 20163372.")
    if len(student_name.strip()) < 2:
        raise ToolError("student_name is too short.")
    if day not in DAYS:
        raise ToolError(f"Invalid day '{day}'. Use Monday to Friday.")
    if time_slot not in TIME_SLOTS:
        raise ToolError(f"Invalid time_slot. Use one of: {', '.join(TIME_SLOTS)}")
    if len(purpose.strip()) < 3:
        raise ToolError("Please give a purpose for the booking.")

    try:
        room = find_room(room_id)
        bookings = load_json(BOOKINGS_FILE)
    except (FileNotFoundError, ValueError) as error:
        raise ToolError(str(error))

    if room is None:
        raise ToolError(f"Room '{room_id}' not found. Read campus://rooms for the room IDs.")
    if not room["available"]:
        raise ToolError(f"Room {room['room_id']} is not available for booking.")

    for booking in bookings:
        if (booking["room_id"] == room["room_id"] and booking["day"] == day
                and booking["time_slot"] == time_slot):
            raise ToolError(f"{room['room_id']} is already booked on {day} {time_slot}.")

    new_booking = {
        "booking_id": f"BK{1001 + len(bookings)}",
        "room_id": room["room_id"],
        "student_id": student_id.strip(),
        "student_name": student_name.strip(),
        "day": day,
        "time_slot": time_slot,
        "purpose": purpose.strip(),
    }
    bookings.append(new_booking)
    save_bookings(bookings)

    return {"message": "Booking confirmed", "booking": new_booking}



@mcp.prompt()
def meeting_planner(topic: str, attendees: int = 4, campus: str = "East Perth",
                    day: str = "Wednesday") -> str:
    """Plan a group meeting on campus and pick a suitable room."""
    if len(topic.strip()) < 3:
        raise PromptError("topic must be at least 3 characters.")
    if attendees < 1 or attendees > 100:
        raise PromptError("attendees must be between 1 and 100.")
    try:
        campus = fix_campus_name(campus)
    except ValueError as error:
        raise PromptError(str(error))
    day = day.strip().title()
    if day not in DAYS:
        raise PromptError("day must be Monday to Friday.")

    return (
        f"Help me plan a meeting about '{topic.strip()}' for {attendees} people "
        f"at the {campus} campus on {day}."
        f"\n1. Call search_rooms(campus={campus!r}, min_seats={attendees}) to find rooms."
        "\n2. Pick the best room and say why the seats and equipment suit the meeting."
        "\n3. Write a short agenda with three items and times."
        "\n4. List the details needed to confirm it with the book_room tool."
    )


@mcp.prompt()
def study_session_plan(unit_code: str, topic: str, minutes: int = 60) -> str:
    """Make a study plan for a TAFE unit using a campus study room."""
    if len(unit_code.strip()) < 4:
        raise PromptError("unit_code looks wrong, for example ICTPRG553.")
    if len(topic.strip()) < 3:
        raise PromptError("topic must be at least 3 characters.")
    if minutes < 15 or minutes > 240:
        raise PromptError("minutes must be between 15 and 240.")

    return (
        f"Make a {minutes} minute study plan for unit {unit_code.strip().upper()} "
        f"on the topic '{topic.strip()}'."
        "\n1. Read campus://rooms and suggest a quiet room or study pod that is available."
        "\n2. Split the time into revision, hands on coding practice and a short quiz."
        "\n3. Finish with three quiz questions and their answers."
        "\nUse simple language for a Certificate IV student."
    )


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    """Simple check that the HTTP server is running."""
    return PlainTextResponse("OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Smart Campus Assistant MCP server")
    parser.add_argument("--transport", choices=("http", "stdio"), default="http")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=os.environ.get("PORT", "8000"))
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="http", host=args.host, port=args.port, stateless_http=True)
