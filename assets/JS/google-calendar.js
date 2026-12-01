/**
 * SOUTH SOUND MASSAGE
 * Google Calendar API connection
 */

"use strict";

const GoogleCalendarAPI = (() => {

    const API_URL =
        "https://script.google.com/macros/s/AKfycbwLBAsqouVVV08l79aKxUJMWz0X1tCxKonPdtMqG_XMgyIblfzxhvfNDvdHgnh093ylvA/exec";


    /* =====================================
       SEND REQUEST
    ===================================== */

    async function request(action, parameters = {}) {

        if (!API_URL.startsWith("https://script.google.com/")) {
            throw new Error(
                "Google Calendar API has not been configured."
            );
        }

        const controller = new AbortController();

        const timeout = setTimeout(() => {
            controller.abort();
        }, 45000);

        const body = new URLSearchParams({
            action: action,
            ...parameters
        });

        try {

            const response = await fetch(API_URL, {

                method: "POST",

                body: body,

                redirect: "follow",

                credentials: "omit",

                signal: controller.signal

            });

            if (!response.ok) {
                throw new Error(
                    "The booking service is unavailable."
                );
            }

            const result = await response.json();

            if (!result.ok) {
                throw new Error(
                    result.error || "The request could not be completed."
                );
            }

            return result;

        } catch (error) {

            if (error.name === "AbortError") {
                throw new Error(
                    "The request timed out. Please try again."
                );
            }

            throw error;

        } finally {

            clearTimeout(timeout);

        }
    }


    /* =====================================
       GET AVAILABLE APPOINTMENTS
    ===================================== */

    async function getAvailability(token, date, duration) {

        return request("availability", {

            token: token,

            date: date,

            duration: String(duration)

        });
    }


    /* =====================================
       RESERVE PRELIMINARY APPOINTMENT
    ===================================== */

    async function createBooking(
        token,
        date,
        start,
        duration
    ) {

        return request("book", {

            token: token,

            date: date,

            start: start,

            duration: String(duration)

        });
    }


    /* =====================================
       PUBLIC FUNCTIONS
    ===================================== */

    return Object.freeze({

        getAvailability,

        createBooking

    });

})();