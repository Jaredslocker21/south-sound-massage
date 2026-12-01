/**
 * SOUTH SOUND MASSAGE
 * Live Google Calendar booking interface
 */

"use strict";

/* =====================================
   CONFIGURATION
===================================== */

const TIMEZONE = "Europe/Stockholm";
const MAX_BOOKING_DAYS = 60;


/* =====================================
   HTML ELEMENTS
===================================== */

const calendarDays = document.getElementById("calendar-days");
const monthYear = document.getElementById("month-year");
const selectedDateLabel = document.getElementById("selected-date");
const timeSlots = document.getElementById("time-slots");
const bookButton = document.getElementById("book-button");
const bookingStatus = document.getElementById("booking-status");
const availabilityMessage = document.getElementById("availability-message");
const loadingIndicator = document.getElementById("calendar-loading");
const appointmentSummary = document.getElementById("appointment-summary");
const linkStatus = document.getElementById("link-status");
const bookingInterface = document.getElementById("booking-interface");
const bookingSuccess = document.getElementById("booking-success");
const prevMonth = document.getElementById("prev-month");
const nextMonth = document.getElementById("next-month");


/* =====================================
   BOOKING TOKEN
===================================== */

const fragmentParams = new URLSearchParams(
    window.location.hash.slice(1)
);

const queryParams = new URLSearchParams(
    window.location.search
);

const bookingToken =
    fragmentParams.get("token") ||
    queryParams.get("token") ||
    "";


/* =====================================
   DATE HELPERS
===================================== */

function stockholmToday() {

    const parts = new Intl.DateTimeFormat("en-GB", {
        timeZone: TIMEZONE,
        year: "numeric",
        month: "2-digit",
        day: "2-digit"
    }).formatToParts(new Date());

    const values = Object.fromEntries(
        parts.map(part => [
            part.type,
            part.value
        ])
    );

    return new Date(Date.UTC(
        Number(values.year),
        Number(values.month) - 1,
        Number(values.day)
    ));
}


function dateKey(date) {
    return date.toISOString().slice(0, 10);
}


function formatDate(date) {

    return new Intl.DateTimeFormat("en-GB", {
        timeZone: "UTC",
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric"
    }).format(date);
}


function formatAppointment(date) {

    return new Intl.DateTimeFormat("en-GB", {
        timeZone: TIMEZONE,
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23"
    }).format(new Date(date));
}


/* =====================================
   CALENDAR STATE
===================================== */

const today = stockholmToday();

const lastBookingDate = new Date(today);

lastBookingDate.setUTCDate(
    lastBookingDate.getUTCDate() +
    MAX_BOOKING_DAYS
);

let currentMonth = today.getUTCMonth();
let currentYear = today.getUTCFullYear();

let selectedDate = null;
let selectedSlot = null;
let selectedDuration = 60;

let requestNumber = 0;
let submittingBooking = false;


/* =====================================
   CALENDAR RENDERING
===================================== */

function renderCalendar() {

    calendarDays.innerHTML = "";

    const firstDay = new Date(Date.UTC(
        currentYear,
        currentMonth,
        1
    ));

    const totalDays = new Date(Date.UTC(
        currentYear,
        currentMonth + 1,
        0
    )).getUTCDate();

    const offset =
        (firstDay.getUTCDay() + 6) % 7;

    monthYear.textContent =
        new Intl.DateTimeFormat("en-GB", {
            timeZone: "UTC",
            month: "long",
            year: "numeric"
        }).format(firstDay);


    /* Empty spaces before first day */

    for (let i = 0; i < offset; i++) {

        const empty = document.createElement("span");

        empty.setAttribute("aria-hidden", "true");

        calendarDays.appendChild(empty);
    }


    /* Calendar dates */

    for (let day = 1; day <= totalDays; day++) {

        const date = new Date(Date.UTC(
            currentYear,
            currentMonth,
            day
        ));

        const button = document.createElement("button");

        button.type = "button";
        button.textContent = day;
        button.className = "calendar-day";

        button.disabled =
            submittingBooking ||
            date < today ||
            date > lastBookingDate;

        button.setAttribute(
            "aria-label",
            formatDate(date)
        );

        const isSelected =
            selectedDate &&
            dateKey(date) === dateKey(selectedDate);

        button.setAttribute(
            "aria-pressed",
            String(Boolean(isSelected))
        );

        if (dateKey(date) === dateKey(today)) {

            button.classList.add("today");

            button.setAttribute(
                "aria-current",
                "date"
            );
        }

        if (isSelected) {
            button.classList.add("selected");
        }

        button.addEventListener("click", () => {
            selectDate(date);
        });

        calendarDays.appendChild(button);
    }


    /* Navigation limits */

    prevMonth.disabled =
        submittingBooking ||
        (
            currentYear === today.getUTCFullYear() &&
            currentMonth === today.getUTCMonth()
        );

    nextMonth.disabled =
        submittingBooking ||
        (
            currentYear === lastBookingDate.getUTCFullYear() &&
            currentMonth === lastBookingDate.getUTCMonth()
        );
}


/* =====================================
   MONTH NAVIGATION
===================================== */

function changeMonth(direction) {

    if (submittingBooking) return;

    const next = new Date(Date.UTC(
        currentYear,
        currentMonth + direction,
        1
    ));

    const firstAllowedMonth = new Date(Date.UTC(
        today.getUTCFullYear(),
        today.getUTCMonth(),
        1
    ));

    const lastAllowedMonth = new Date(Date.UTC(
        lastBookingDate.getUTCFullYear(),
        lastBookingDate.getUTCMonth(),
        1
    ));

    if (
        next < firstAllowedMonth ||
        next > lastAllowedMonth
    ) return;

    currentMonth = next.getUTCMonth();
    currentYear = next.getUTCFullYear();

    renderCalendar();
}


/* =====================================
   APPOINTMENT DURATION
===================================== */

document.querySelectorAll(".duration-button")
    .forEach(button => {

        button.addEventListener("click", () => {

            if (submittingBooking) return;

            selectedDuration =
                Number(button.dataset.duration);

            document.querySelectorAll(".duration-button")
                .forEach(item => {

                    item.classList.remove("selected");

                    item.setAttribute(
                        "aria-pressed",
                        "false"
                    );
                });

            button.classList.add("selected");

            button.setAttribute(
                "aria-pressed",
                "true"
            );

            resetSelectedSlot();

            if (selectedDate) {
                loadAvailability();
            }
        });
    });


/* =====================================
   DATE SELECTION
===================================== */

function selectDate(date) {

    if (submittingBooking) return;

    selectedDate = date;

    selectedDateLabel.textContent =
        formatDate(date);

    resetSelectedSlot();

    renderCalendar();

    loadAvailability();
}


/* =====================================
   RESET APPOINTMENT SELECTION
===================================== */

function resetSelectedSlot() {

    selectedSlot = null;

    bookButton.disabled = true;

    appointmentSummary.hidden = true;

    bookingStatus.textContent = "";

    bookingStatus.classList.remove("error");
}


/* =====================================
   LOAD LIVE GOOGLE CALENDAR AVAILABILITY
===================================== */

async function loadAvailability() {

    if (!selectedDate || submittingBooking) return;

    const currentRequest = ++requestNumber;

    resetSelectedSlot();

    timeSlots.innerHTML = "";

    availabilityMessage.textContent = "";

    loadingIndicator.hidden = false;

    try {

        const result =
            await GoogleCalendarAPI.getAvailability(
                bookingToken,
                dateKey(selectedDate),
                selectedDuration
            );

        // Ignore outdated requests when the
        // customer changes date or duration.

        if (currentRequest !== requestNumber) {
            return;
        }

        const slots = result.slots || [];

        if (slots.length === 0) {

            availabilityMessage.textContent =
                "No appointments available for this date. Please select another date.";

            return;
        }

        availabilityMessage.textContent =
            "Available " +
            selectedDuration +
            "-minute appointments:";

        renderTimeSlots(slots);

    } catch (error) {

        if (currentRequest !== requestNumber) {
            return;
        }

        availabilityMessage.textContent =
            error.message ||
            "Unable to check availability.";

        console.error(
            "Google Calendar availability error:",
            error
        );

    } finally {

        if (currentRequest === requestNumber) {
            loadingIndicator.hidden = true;
        }
    }
}


/* =====================================
   RENDER AVAILABLE APPOINTMENTS
===================================== */

function renderTimeSlots(slots) {

    timeSlots.innerHTML = "";

    slots.forEach(slot => {

        const button = document.createElement("button");

        button.type = "button";

        button.textContent = slot.time;

        button.className = "time-slot";

        button.setAttribute(
            "aria-pressed",
            "false"
        );

        button.addEventListener("click", () => {

            if (submittingBooking) return;

            selectTimeSlot(slot, button);
        });

        timeSlots.appendChild(button);
    });
}


/* =====================================
   SELECT APPOINTMENT TIME
===================================== */

function selectTimeSlot(slot, button) {

    selectedSlot = slot;

    document.querySelectorAll(".time-slot")
        .forEach(item => {

            item.classList.remove("selected");

            item.setAttribute(
                "aria-pressed",
                "false"
            );
        });

    button.classList.add("selected");

    button.setAttribute(
        "aria-pressed",
        "true"
    );

    document.getElementById("summary-date")
        .textContent = formatDate(selectedDate);

    document.getElementById("summary-time")
        .textContent = "Time: " + slot.time;

    document.getElementById("summary-duration")
        .textContent =
            "Duration: " +
            selectedDuration +
            " minutes";

    appointmentSummary.hidden = false;

    bookingStatus.textContent = "";

    bookingStatus.classList.remove("error");

    bookButton.disabled = false;
}


/* =====================================
   DISABLE CONTROLS DURING BOOKING
===================================== */

function setSubmitting(value) {

    submittingBooking = value;

    document.querySelectorAll(".duration-button, .time-slot")
        .forEach(button => {
            button.disabled = value;
        });

    bookButton.disabled =
        value || !selectedSlot;

    renderCalendar();
}


/* =====================================
   SUBMIT PRELIMINARY APPOINTMENT
===================================== */

async function submitBooking() {

    if (
        !selectedDate ||
        !selectedSlot ||
        submittingBooking
    ) return;

    const date = dateKey(selectedDate);

    const start = selectedSlot.start;

    const duration = selectedDuration;

    setSubmitting(true);

    bookButton.textContent =
        "Reserving appointment...";

    bookingStatus.textContent = "";

    bookingStatus.classList.remove("error");

    let succeeded = false;

    try {

        const result =
            await GoogleCalendarAPI.createBooking(
                bookingToken,
                date,
                start,
                duration
            );

        bookingInterface.hidden = true;

        bookingSuccess.hidden = false;

        const actualDuration = Math.round(
            (
                new Date(result.end).getTime() -
                new Date(result.start).getTime()
            ) / 60000
        );

        document.getElementById("confirmed-appointment")
            .textContent =
                formatAppointment(result.start) +
                " · " +
                actualDuration +
                " minutes";

        succeeded = true;

    } catch (error) {

        setSubmitting(false);

        await loadAvailability();

        bookingStatus.classList.add("error");

        bookingStatus.textContent =
            error.message ||
            "Your appointment could not be reserved.";

        console.error(
            "Booking error:",
            error
        );

    } finally {

        if (!succeeded) {
            setSubmitting(false);
        }

        bookButton.textContent =
            "Request appointment";
    }
}


/* =====================================
   EVENT LISTENERS
===================================== */

prevMonth.addEventListener("click", () => {
    changeMonth(-1);
});

nextMonth.addEventListener("click", () => {
    changeMonth(1);
});

bookButton.addEventListener(
    "click",
    submitBooking
);


/* =====================================
   INITIALISE BOOKING CALENDAR
===================================== */

function initialiseCalendar() {

    renderCalendar();

    if (!/^[a-f0-9]{64}$/i.test(bookingToken)) {

        linkStatus.hidden = false;

        linkStatus.textContent =
            "Please open the personal booking link from your registration email. If you have not registered, please use our contact page.";

        bookingInterface.hidden = true;

        const contactLink = document.createElement("a");

        contactLink.href = "contact.html";

        contactLink.textContent =
            " Contact South Sound Massage.";

        linkStatus.appendChild(contactLink);
    }
}

initialiseCalendar();