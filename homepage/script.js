// Shared interactions for every page of Shipeng's Corner.

document.addEventListener("DOMContentLoaded", function ()
{
    const root = document.documentElement;
    const themeToggle = document.getElementById("themeToggle");

    function applyTheme(theme)
    {
        root.setAttribute("data-bs-theme", theme);
        if (themeToggle)
        {
            themeToggle.textContent = theme === "dark" ? "Light mode" : "Dark mode";
            themeToggle.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
        }
    }

    let savedTheme = null;
    try
    {
        savedTheme = window.localStorage.getItem("shipeng-theme");
    }
    catch (error)
    {
        savedTheme = null;
    }
    applyTheme(savedTheme === "dark" ? "dark" : "light");

    if (themeToggle)
    {
        themeToggle.addEventListener("click", function ()
        {
            const nextTheme = root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
            applyTheme(nextTheme);
            try
            {
                window.localStorage.setItem("shipeng-theme", nextTheme);
            }
            catch (error)
            {
                // The theme still changes for this page if storage is unavailable.
            }
        });
    }

    // Home page: cycle through a small collection of quotations.
    const quotes = [
        { text: "The important thing is not to stop questioning.", author: "Albert Einstein" },
        { text: "It always seems impossible until it is done.", author: "Nelson Mandela" },
        { text: "The only way to do great work is to love what you do.", author: "Steve Jobs" },
        { text: "Not all those who wander are lost.", author: "J.R.R. Tolkien" },
        { text: "We are what we repeatedly do. Excellence, then, is not an act, but a habit.", author: "Will Durant" }
    ];
    const quoteButton = document.getElementById("quoteButton");
    const quoteText = document.getElementById("quoteText");
    const quoteAuthor = document.getElementById("quoteAuthor");
    let quoteIndex = 0;

    if (quoteButton && quoteText && quoteAuthor)
    {
        quoteButton.addEventListener("click", function ()
        {
            quoteIndex = (quoteIndex + 1) % quotes.length;
            quoteText.textContent = quotes[quoteIndex].text;
            quoteAuthor.textContent = quotes[quoteIndex].author;
        });
    }

    // Hobbies page: suggest a small weekend adventure.
    const challenges = [
        "Visit a bookstore or library and pick a book by its cover.",
        "Take a walk with your camera and photograph five blue things.",
        "Try a recipe from a country you have never cooked before.",
        "Write a short note to someone who helped you recently.",
        "Spend an hour learning one small feature of a tool you use every day.",
        "Find a park you have never visited and take the long way home."
    ];
    const challengeButton = document.getElementById("challengeButton");
    const challengeText = document.getElementById("challengeText");
    let lastChallenge = -1;

    if (challengeButton && challengeText)
    {
        challengeButton.addEventListener("click", function ()
        {
            let index = Math.floor(Math.random() * challenges.length);
            if (challenges.length > 1 && index === lastChallenge)
            {
                index = (index + 1) % challenges.length;
            }
            lastChallenge = index;
            challengeText.textContent = challenges[index];
        });
    }

    // Contact page: validate the demo form and show a friendly Bootstrap alert.
    const contactForm = document.getElementById("contactForm");
    const formFeedback = document.getElementById("formFeedback");

    if (contactForm && formFeedback)
    {
        contactForm.addEventListener("submit", function (event)
        {
            event.preventDefault();
            const name = document.getElementById("name").value.trim();
            const email = document.getElementById("email").value.trim();
            const message = document.getElementById("message").value.trim();
            const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

            if (name.length === 0 || !emailPattern.test(email) || message.length === 0)
            {
                formFeedback.className = "alert alert-danger mt-3 mb-0";
                formFeedback.textContent = "Please fill in every field and enter a valid email address.";
                return;
            }

            formFeedback.className = "alert alert-success mt-3 mb-0";
            formFeedback.textContent = "Thanks, " + name + "! Your message looks good. This demo form does not send data anywhere.";
            contactForm.reset();
        });
    }
});
