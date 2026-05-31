// Updated script.js
async function checkAvailability() {
    const lot = document.getElementById('lotSelect').value;
    try {
        // First process the video to get updated slot data
        const processResponse = await fetch(`/process_video?lot=${lot}`);
        if (!processResponse.ok) {
            throw new Error('Failed to process video');
        }
        
        // Then redirect to booking page
        window.location.href = `/booking?lot=${lot}`;
    } catch (error) {
        console.error('Error:', error);
        alert('Failed to check availability. Please try again.');
    }
}

async function loadSlots() {
    const res = await fetch('/get_slots');
    const data = await res.json();

    const list = document.getElementById('slotList');
    list.innerHTML = ''; // clear old items

    data.forEach(slot => {
        const item = document.createElement('li');
        item.textContent = `Slot ${slot['Slot ID']} - ${slot['Status']}`;
        list.appendChild(item);
    });
}

function viewSlots() {
    const lot = document.getElementById('lotSelect').value;
    console.log(`Processing lot ${lot}`);
    window.location.href = `/slots?lot=${lot}`;
}

// Function to confirm booking (for slots page)
function confirmBooking() {
    // Get the selected slot if any
    const selectedSlot = document.querySelector('.parking-slot.selected');
    if (!selectedSlot) {
        alert('Please select a parking slot first');
        return;
    }
    
    const slotId = selectedSlot.querySelector('.slot-id').textContent;
    const lot = new URLSearchParams(window.location.search).get('lot');
    const vehicle = new URLSearchParams(window.location.search).get('vehicle');
    const duration = new URLSearchParams(window.location.search).get('duration');
    
    // Here you would typically send this data to your backend
    console.log(`Booking confirmed: Lot ${lot}, Slot ${slotId}, Vehicle ${vehicle}, Duration ${duration} hours`);
    
    // For now, just show a confirmation
    alert(`Booking confirmed for Slot ${slotId}!`);
}

const showPassword = document.getElementById("showPassword");
const password = document.getElementById("password");
showPassword.addEventListener("click", () => {
    const type = password.type === "password" ? "text" : "password";
    password.type = type;
    showPassword.classList.toggle("fa-eye");
    showPassword.classList.toggle("fa-eye-slash");
});