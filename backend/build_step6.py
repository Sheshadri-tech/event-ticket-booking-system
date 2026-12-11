import os
import subprocess
import sys

ROOT = r"D:\event-ticket-booking-system"
BACKEND = os.path.join(ROOT, "backend")
FRONTEND = os.path.join(ROOT, "frontend")

def write_file(base_dir, rel_path, content):
    full_path = os.path.join(base_dir, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)

def run_cmd(args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=False)

# --- 1. BACKEND DATABASE SEED SCRIPT ---
write_file(BACKEND, "seed.py", '''from datetime import datetime, timedelta, timezone
from app.core.security import hash_password
from app.db.mongodb import get_database, init_indexes

def seed_database():
    db = get_database()
    init_indexes(db)

    demo_users = [
        {
            "name": "EventHub Admin",
            "email": "admin@eventhub.com",
            "password": hash_password("Admin123"),
            "role": "ADMIN",
            "created_at": datetime.now(timezone.utc),
        },
        {
            "name": "Varsha K",
            "email": "user@eventhub.com",
            "password": hash_password("User123"),
            "role": "USER",
            "created_at": datetime.now(timezone.utc),
        },
    ]
    for u in demo_users:
        db["users"].update_one({"email": u["email"]}, {"$setOnInsert": u}, upsert=True)

    admin_doc = db["users"].find_one({"email": "admin@eventhub.com"})
    admin_id = str(admin_doc["_id"])

    if db["events"].count_documents({}) == 0:
        now = datetime.now(timezone.utc)
        events = [
            {
                "title": "Bengaluru AI & Cloud Summit 2026",
                "description": "Full-day developer conference covering generative AI, distributed systems, and cloud architecture with live workshops.",
                "category": "Technology",
                "venue": "Bengaluru International Exhibition Centre",
                "city": "Bengaluru",
                "date": now + timedelta(days=10),
                "total_seats": 250,
                "available_seats": 250,
                "price": 999.0,
                "created_by": admin_id,
                "created_at": now,
            },
            {
                "title": "Indie & Fusion Music Festival",
                "description": "An evening of live indie rock, classical fusion, and acoustic performances under the stars.",
                "category": "Music",
                "venue": "Jayamahal Palace Grounds",
                "city": "Bengaluru",
                "date": now + timedelta(days=14),
                "total_seats": 500,
                "available_seats": 500,
                "price": 1499.0,
                "created_by": admin_id,
                "created_at": now,
            },
            {
                "title": "Stand-Up Comedy Special: Late Night Laughs",
                "description": "Top touring comedians bring their sharpest observational humor and crowd work to Koramangala.",
                "category": "Comedy",
                "venue": "The Underground Comedy Club, Koramangala",
                "city": "Bengaluru",
                "date": now + timedelta(days=7),
                "total_seats": 120,
                "available_seats": 120,
                "price": 499.0,
                "created_by": admin_id,
                "created_at": now,
            },
            {
                "title": "Startup Founders & Investor Mixer",
                "description": "Curated networking evening for early-stage builders, product leaders, and seed investors.",
                "category": "Business",
                "venue": "WeWork Prestige Cube, Lavelle Road",
                "city": "Bengaluru",
                "date": now + timedelta(days=18),
                "total_seats": 80,
                "available_seats": 80,
                "price": 799.0,
                "created_by": admin_id,
                "created_at": now,
            },
            {
                "title": "Midnight Marathon & Fitness Carnival",
                "description": "5K, 10K, and Half-Marathon categories with live DJ zones, hydration stations, and finisher medals.",
                "category": "Sports",
                "venue": "Cubbon Park North Gate",
                "city": "Bengaluru",
                "date": now + timedelta(days=21),
                "total_seats": 400,
                "available_seats": 400,
                "price": 650.0,
                "created_by": admin_id,
                "created_at": now,
            },
            {
                "title": "Mumbai Street Food & Craft Expo",
                "description": "Over 60 artisanal food stalls, live culinary demos, and regional delicacies.",
                "category": "Food",
                "venue": "Jio World Garden, BKC",
                "city": "Mumbai",
                "date": now + timedelta(days=12),
                "total_seats": 300,
                "available_seats": 300,
                "price": 350.0,
                "created_by": admin_id,
                "created_at": now,
            },
        ]
        db["events"].insert_many(events)
        print(f"Seeded {len(events)} events and 2 demo users successfully!")
    else:
        print("Events already exist; ensured demo users are present.")

if __name__ == "__main__":
    seed_database()
''')

print("=== 1/3 Seeding MongoDB Atlas with sample events & demo accounts ===")
run_cmd([sys.executable, "seed.py"], cwd=BACKEND)

# --- 2. REACT + VITE FRONTEND ---
write_file(FRONTEND, "package.json", '''{
  "name": "event-ticket-booking-frontend",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "lucide-react": "^0.468.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.3.4",
    "autoprefixer": "^10.4.20",
    "postcss": "^8.4.49",
    "tailwindcss": "^3.4.17",
    "vite": "^6.0.3"
  }
}
''')

write_file(FRONTEND, "vite.config.js", '''import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173
  }
});
''')

write_file(FRONTEND, "tailwind.config.js", '''/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {},
  },
  plugins: [],
};
''')

write_file(FRONTEND, "postcss.config.js", '''export default {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
  },
};
''')

write_file(FRONTEND, "index.html", '''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>EventPass — Live Event Ticket Booking</title>
  </head>
  <body class="bg-slate-950 text-slate-100 antialiased">
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
''')

write_file(FRONTEND, "src/index.css", '''@tailwind base;
@tailwind components;
@tailwind utilities;
''')

write_file(FRONTEND, "src/api.js", '''const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

export async function apiRequest(path, options = {}) {
  const token = localStorage.getItem('token');
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Something went wrong');
  }
  return data;
}
''')

write_file(FRONTEND, "src/App.jsx", '''import React, { useEffect, useState } from 'react';
import {
  Calendar,
  MapPin,
  Ticket,
  Search,
  PlusCircle,
  Trash2,
  LogOut,
  UserCheck,
  ShieldCheck,
  X,
  CheckCircle2,
  AlertCircle,
  Sparkles,
} from 'lucide-react';
import { apiRequest } from './api';

const CATEGORIES = ['All', 'Technology', 'Music', 'Comedy', 'Business', 'Sports', 'Food'];

export default function App() {
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('user');
    return saved ? JSON.parse(saved) : null;
  });
  const [activeTab, setActiveTab] = useState('events');
  const [events, setEvents] = useState([]);
  const [bookings, setBookings] = useState([]);
  const [allBookings, setAllBookings] = useState([]);
  const [loading, setLoading] = useState(false);

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const [city, setCity] = useState('');

  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState('login');
  const [selectedEvent, setSelectedEvent] = useState(null);
  const [seatCount, setSeatCount] = useState(1);
  const [toast, setToast] = useState(null);

  const [authForm, setAuthForm] = useState({
    name: '',
    email: '',
    password: '',
    role: 'USER',
  });

  const [eventForm, setEventForm] = useState({
    title: '',
    description: '',
    category: 'Technology',
    venue: '',
    city: 'Bengaluru',
    date: '',
    total_seats: 100,
    price: 499,
  });

  const showToast = (message, type = 'success') => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 4000);
  };

  const loadEvents = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.append('search', search.trim());
      if (category !== 'All') params.append('category', category);
      if (city.trim()) params.append('city', city.trim());
      const query = params.toString() ? `?${params.toString()}` : '';
      const data = await apiRequest(`/api/events${query}`);
      setEvents(data);
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  const loadUserBookings = async () => {
    if (!user) return;
    try {
      const data = await apiRequest('/api/bookings/me');
      setBookings(data);
      if (user.role === 'ADMIN') {
        const adminData = await apiRequest('/api/bookings/all');
        setAllBookings(adminData);
      }
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  useEffect(() => {
    loadEvents();
  }, [search, category, city]);

  useEffect(() => {
    if (user) {
      loadUserBookings();
    } else {
      setBookings([]);
      setAllBookings([]);
    }
  }, [user]);

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    try {
      if (authMode === 'register') {
        await apiRequest('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify(authForm),
        });
        showToast('Account created! Signing you in...');
      }
      const loginData = await apiRequest('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({
          email: authForm.email,
          password: authForm.password,
        }),
      });
      localStorage.setItem('token', loginData.access_token);
      localStorage.setItem('user', JSON.stringify(loginData.user));
      setUser(loginData.user);
      setAuthOpen(false);
      showToast(`Welcome back, ${loginData.user.name}!`);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const quickDemoLogin = async (email, password) => {
    try {
      const loginData = await apiRequest('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      });
      localStorage.setItem('token', loginData.access_token);
      localStorage.setItem('user', JSON.stringify(loginData.user));
      setUser(loginData.user);
      setAuthOpen(false);
      showToast(`Signed in as ${loginData.user.name} (${loginData.user.role})`);
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setUser(null);
    setActiveTab('events');
    showToast('Logged out successfully');
  };

  const handleConfirmBooking = async () => {
    if (!selectedEvent) return;
    try {
      await apiRequest('/api/bookings', {
        method: 'POST',
        body: JSON.stringify({
          event_id: selectedEvent.id,
          seats_booked: Number(seatCount),
        }),
      });
      showToast(`Booked ${seatCount} ticket(s) for ${selectedEvent.title}!`);
      setSelectedEvent(null);
      setSeatCount(1);
      loadEvents();
      loadUserBookings();
      setActiveTab('bookings');
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleCancelBooking = async (bookingId) => {
    try {
      await apiRequest(`/api/bookings/${bookingId}/cancel`, { method: 'POST' });
      showToast('Booking cancelled and seats restored.');
      loadEvents();
      loadUserBookings();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleCreateEvent = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/api/events', {
        method: 'POST',
        body: JSON.stringify({
          ...eventForm,
          date: new Date(eventForm.date).toISOString(),
          total_seats: Number(eventForm.total_seats),
          price: Number(eventForm.price),
        }),
      });
      showToast('New event published!');
      setEventForm({
        title: '',
        description: '',
        category: 'Technology',
        venue: '',
        city: 'Bengaluru',
        date: '',
        total_seats: 100,
        price: 499,
      });
      loadEvents();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const handleDeleteEvent = async (eventId) => {
    try {
      await apiRequest(`/api/events/${eventId}`, { method: 'DELETE' });
      showToast('Event deleted.');
      loadEvents();
    } catch (err) {
      showToast(err.message, 'error');
    }
  };

  const totalRevenue = allBookings
    .filter((b) => b.status === 'CONFIRMED')
    .reduce((sum, b) => sum + b.total_amount, 0);

  return (
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 flex items-center gap-2 px-4 py-3 rounded-xl shadow-2xl border ${
            toast.type === 'error'
              ? 'bg-rose-950/90 border-rose-500 text-rose-100'
              : 'bg-emerald-950/90 border-emerald-500 text-emerald-100'
          }`}
        >
          {toast.type === 'error' ? <AlertCircle className="w-5 h-5" /> : <CheckCircle2 className="w-5 h-5" />}
          <span className="text-sm font-medium">{toast.message}</span>
        </div>
      )}

      <header className="sticky top-0 z-40 backdrop-blur-md bg-slate-950/80 border-b border-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <div
            onClick={() => setActiveTab('events')}
            className="flex items-center gap-2.5 cursor-pointer"
          >
            <div className="bg-indigo-600 p-2 rounded-xl">
              <Ticket className="w-5 h-5 text-white" />
            </div>
            <span className="text-xl font-bold tracking-tight">
              Event<span className="text-indigo-400">Pass</span>
            </span>
          </div>

          <nav className="flex items-center gap-2 sm:gap-4">
            <button
              onClick={() => setActiveTab('events')}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium transition ${
                activeTab === 'events'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              Explore Events
            </button>

            {user && (
              <button
                onClick={() => setActiveTab('bookings')}
                className={`px-3 py-1.5 rounded-lg text-sm font-medium transition ${
                  activeTab === 'bookings'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800'
                }`}
              >
                My Tickets ({bookings.filter((b) => b.status === 'CONFIRMED').length})
              </button>
            )}

            {user?.role === 'ADMIN' && (
              <button
                onClick={() => setActiveTab('admin')}
                className={`px-3 py-1.5 rounded-lg text-sm font-medium transition flex items-center gap-1.5 ${
                  activeTab === 'admin'
                    ? 'bg-amber-500 text-slate-950 font-semibold'
                    : 'text-amber-400 hover:bg-slate-800'
                }`}
              >
                <ShieldCheck className="w-4 h-4" />
                Admin Studio
              </button>
            )}

            {user ? (
              <div className="flex items-center gap-3 pl-2 border-l border-slate-800">
                <div className="hidden sm:block text-right">
                  <p className="text-xs font-semibold text-white">{user.name}</p>
                  <p className="text-[11px] text-indigo-400">{user.role}</p>
                </div>
                <button
                  onClick={handleLogout}
                  title="Logout"
                  className="p-2 rounded-lg bg-slate-900 hover:bg-rose-950 text-slate-300 hover:text-rose-300 border border-slate-800 transition"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <button
                onClick={() => setAuthOpen(true)}
                className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 transition"
              >
                Sign In
              </button>
            )}
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-8">
        {activeTab === 'events' && (
          <>
            <div className="rounded-3xl bg-gradient-to-br from-indigo-950 via-slate-900 to-slate-900 border border-indigo-500/20 p-6 sm:p-10 mb-8">
              <div className="max-w-2xl">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-indigo-400 bg-indigo-500/10 px-3 py-1 rounded-full mb-3">
                  <Sparkles className="w-3.5 h-3.5" /> Real-Time Seat Inventory
                </span>
                <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-white mb-3">
                  Discover & book unforgettable live experiences.
                </h1>
                <p className="text-slate-400 text-sm sm:text-base">
                  Browse concerts, tech summits, comedy nights, and workshops with instant atomic seat reservation.
                </p>
              </div>

              <div className="mt-6 grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="sm:col-span-2 relative">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                  <input
                    type="text"
                    placeholder="Search events by title or keyword..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-950/80 border border-slate-700 text-sm focus:outline-none focus:border-indigo-500"
                  />
                </div>
                <div className="relative">
                  <MapPin className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
                  <input
                    type="text"
                    placeholder="Filter by city (e.g. Bengaluru)"
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-950/80 border border-slate-700 text-sm focus:outline-none focus:border-indigo-500"
                  />
                </div>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                {CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    onClick={() => setCategory(cat)}
                    className={`px-3.5 py-1.5 rounded-full text-xs font-medium transition ${
                      category === cat
                        ? 'bg-indigo-600 text-white'
                        : 'bg-slate-950/70 text-slate-300 border border-slate-800 hover:border-slate-600'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>

            {loading ? (
              <div className="text-center py-16 text-slate-400">Loading events...</div>
            ) : events.length === 0 ? (
              <div className="text-center py-16 bg-slate-900/50 rounded-2xl border border-slate-800">
                <p className="text-slate-400">No events match your filters.</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {events.map((ev) => {
                  const soldOut = ev.available_seats <= 0;
                  return (
                    <div
                      key={ev.id}
                      className="flex flex-col justify-between rounded-2xl bg-slate-900 border border-slate-800 hover:border-indigo-500/40 p-6 transition shadow-lg"
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2 mb-3">
                          <span className="px-2.5 py-1 rounded-md text-xs font-semibold bg-indigo-500/10 text-indigo-400">
                            {ev.category}
                          </span>
                          <span
                            className={`text-xs font-medium px-2.5 py-1 rounded-md ${
                              soldOut
                                ? 'bg-rose-500/10 text-rose-400'
                                : 'bg-emerald-500/10 text-emerald-400'
                            }`}
                          >
                            {soldOut ? 'Sold Out' : `${ev.available_seats} / ${ev.total_seats} seats left`}
                          </span>
                        </div>

                        <h3 className="text-lg font-bold text-white mb-2">{ev.title}</h3>
                        <p className="text-sm text-slate-400 line-clamp-2 mb-4">{ev.description}</p>

                        <div className="space-y-1.5 text-xs text-slate-300 mb-6">
                          <div className="flex items-center gap-2">
                            <Calendar className="w-4 h-4 text-indigo-400 shrink-0" />
                            <span>{new Date(ev.date).toLocaleString()}</span>
                          </div>
                          <div className="flex items-center gap-2">
                            <MapPin className="w-4 h-4 text-indigo-400 shrink-0" />
                            <span>
                              {ev.venue}, {ev.city}
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="pt-4 border-t border-slate-800 flex items-center justify-between">
                        <div>
                          <span className="text-xs text-slate-400 block">Ticket Price</span>
                          <span className="text-xl font-bold text-white">₹{ev.price}</span>
                        </div>
                        <button
                          disabled={soldOut}
                          onClick={() => {
                            if (!user) {
                              setAuthOpen(true);
                              return;
                            }
                            setSelectedEvent(ev);
                            setSeatCount(1);
                          }}
                          className={`px-4 py-2 rounded-xl text-sm font-semibold transition ${
                            soldOut
                              ? 'bg-slate-800 text-slate-500 cursor-not-allowed'
                              : 'bg-indigo-600 hover:bg-indigo-500 text-white'
                          }`}
                        >
                          {soldOut ? 'Sold Out' : 'Book Tickets'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </>
        )}

        {activeTab === 'bookings' && user && (
          <div>
            <h2 className="text-2xl font-bold mb-6">My Booked Tickets</h2>
            {bookings.length === 0 ? (
              <div className="p-12 text-center bg-slate-900 rounded-2xl border border-slate-800">
                <p className="text-slate-400 mb-4">You haven&apos;t booked any events yet.</p>
                <button
                  onClick={() => setActiveTab('events')}
                  className="px-4 py-2 rounded-xl bg-indigo-600 text-sm font-semibold"
                >
                  Browse Events
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                {bookings.map((b) => (
                  <div
                    key={b.id}
                    className="rounded-2xl bg-slate-900 border border-slate-800 p-6 flex flex-col justify-between"
                  >
                    <div>
                      <div className="flex items-center justify-between mb-3">
                        <span className="text-xs font-mono text-slate-400">#{b.id.slice(-8).toUpperCase()}</span>
                        <span
                          className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                            b.status === 'CONFIRMED'
                              ? 'bg-emerald-500/10 text-emerald-400'
                              : 'bg-rose-500/10 text-rose-400'
                          }`}
                        >
                          {b.status}
                        </span>
                      </div>
                      <h3 className="text-lg font-bold text-white mb-2">{b.event_title}</h3>
                      <div className="text-sm text-slate-300 space-y-1">
                        <p>
                          Seats Booked: <strong className="text-white">{b.seats_booked}</strong>
                        </p>
                        <p>
                          Total Paid: <strong className="text-indigo-400">₹{b.total_amount}</strong>
                        </p>
                        <p className="text-xs text-slate-400">
                          Booked on {new Date(b.booked_at).toLocaleString()}
                        </p>
                      </div>
                    </div>

                    {b.status === 'CONFIRMED' && (
                      <button
                        onClick={() => handleCancelBooking(b.id)}
                        className="mt-5 w-full py-2 rounded-xl border border-rose-500/40 text-rose-400 hover:bg-rose-950/50 text-sm font-medium transition"
                      >
                        Cancel Ticket & Release Seats
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'admin' && user?.role === 'ADMIN' && (
          <div className="space-y-8">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
                <p className="text-xs text-slate-400">Active Events</p>
                <p className="text-2xl font-bold text-white mt-1">{events.length}</p>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
                <p className="text-xs text-slate-400">Confirmed Bookings</p>
                <p className="text-2xl font-bold text-emerald-400 mt-1">
                  {allBookings.filter((b) => b.status === 'CONFIRMED').length}
                </p>
              </div>
              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
                <p className="text-xs text-slate-400">Gross Ticket Revenue</p>
                <p className="text-2xl font-bold text-indigo-400 mt-1">₹{totalRevenue.toFixed(2)}</p>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
              <form
                onSubmit={handleCreateEvent}
                className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4"
              >
                <h3 className="text-lg font-bold flex items-center gap-2">
                  <PlusCircle className="w-5 h-5 text-indigo-400" /> Publish New Event
                </h3>
                <input
                  required
                  placeholder="Event Title"
                  value={eventForm.title}
                  onChange={(e) => setEventForm({ ...eventForm, title: e.target.value })}
                  className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                />
                <textarea
                  required
                  rows={3}
                  placeholder="Event Description"
                  value={eventForm.description}
                  onChange={(e) => setEventForm({ ...eventForm, description: e.target.value })}
                  className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                />
                <div className="grid grid-cols-2 gap-3">
                  <select
                    value={eventForm.category}
                    onChange={(e) => setEventForm({ ...eventForm, category: e.target.value })}
                    className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                  >
                    {CATEGORIES.filter((c) => c !== 'All').map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <input
                    required
                    placeholder="City"
                    value={eventForm.city}
                    onChange={(e) => setEventForm({ ...eventForm, city: e.target.value })}
                    className="px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                  />
                </div>
                <input
                  required
                  placeholder="Venue Address"
                  value={eventForm.venue}
                  onChange={(e) => setEventForm({ ...eventForm, venue: e.target.value })}
                  className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                />
                <input
                  required
                  type="datetime-local"
                  value={eventForm.date}
                  onChange={(e) => setEventForm({ ...eventForm, date: e.target.value })}
                  className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                />
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-slate-400">Total Seats</label>
                    <input
                      required
                      type="number"
                      min="1"
                      value={eventForm.total_seats}
                      onChange={(e) => setEventForm({ ...eventForm, total_seats: e.target.value })}
                      className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                    />
                  </div>
                  <div>
                    <label className="text-xs text-slate-400">Price (₹)</label>
                    <input
                      required
                      type="number"
                      min="0"
                      value={eventForm.price}
                      onChange={(e) => setEventForm({ ...eventForm, price: e.target.value })}
                      className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-sm font-semibold"
                >
                  Create Event
                </button>
              </form>

              <div className="lg:col-span-2 space-y-6">
                <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6">
                  <h3 className="text-lg font-bold mb-4">Manage Listed Events</h3>
                  <div className="space-y-3">
                    {events.map((ev) => (
                      <div
                        key={ev.id}
                        className="flex items-center justify-between p-3.5 rounded-xl bg-slate-950 border border-slate-800"
                      >
                        <div>
                          <p className="font-semibold text-sm text-white">{ev.title}</p>
                          <p className="text-xs text-slate-400">
                            {ev.city} • ₹{ev.price} • {ev.available_seats}/{ev.total_seats} seats left
                          </p>
                        </div>
                        <button
                          onClick={() => handleDeleteEvent(ev.id)}
                          className="p-2 text-rose-400 hover:bg-rose-950 rounded-lg transition"
                          title="Delete Event"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>

      {selectedEvent && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-md w-full p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold">Reserve Tickets</h3>
              <button onClick={() => setSelectedEvent(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="font-semibold text-indigo-400 mb-1">{selectedEvent.title}</p>
            <p className="text-xs text-slate-400 mb-4">
              {selectedEvent.venue}, {selectedEvent.city} • {selectedEvent.available_seats} seats remaining
            </p>

            <label className="block text-xs text-slate-300 mb-1.5">Number of Tickets (Max 20)</label>
            <input
              type="number"
              min="1"
              max={Math.min(20, selectedEvent.available_seats)}
              value={seatCount}
              onChange={(e) => setSeatCount(e.target.value)}
              className="w-full px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm mb-4"
            />

            <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 flex justify-between items-center mb-5">
              <span className="text-sm text-slate-400">Total Payable</span>
              <span className="text-xl font-bold text-white">
                ₹{(Number(seatCount || 0) * selectedEvent.price).toFixed(2)}
              </span>
            </div>

            <button
              onClick={handleConfirmBooking}
              className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-sm font-semibold"
            >
              Confirm Instant Booking
            </button>
          </div>
        </div>
      )}

      {authOpen && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-md w-full p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold">
                {authMode === 'login' ? 'Sign In to EventPass' : 'Create an Account'}
              </h3>
              <button onClick={() => setAuthOpen(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="mb-5 p-3 rounded-xl bg-indigo-950/40 border border-indigo-500/30">
              <p className="text-xs font-semibold text-indigo-300 mb-2">Instant 1-Click Demo Login:</p>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => quickDemoLogin('user@eventhub.com', 'User123')}
                  className="flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium"
                >
                  <UserCheck className="w-3.5 h-3.5 text-emerald-400" /> Demo User
                </button>
                <button
                  type="button"
                  onClick={() => quickDemoLogin('admin@eventhub.com', 'Admin123')}
                  className="flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium"
                >
                  <ShieldCheck className="w-3.5 h-3.5 text-amber-400" /> Demo Admin
                </button>
              </div>
            </div>

            <form onSubmit={handleAuthSubmit} className="space-y-3.5">
              {authMode === 'register' && (
                <>
                  <input
                    required
                    placeholder="Full Name"
                    value={authForm.name}
                    onChange={(e) => setAuthForm({ ...authForm, name: e.target.value })}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                  />
                  <select
                    value={authForm.role}
                    onChange={(e) => setAuthForm({ ...authForm, role: e.target.value })}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm"
                  >
                    <option value="USER">Standard User (Book Tickets)</option>
                    <option value="ADMIN">Event Organizer (Admin)</option>
                  </select>
                </>
              )}
              <input
                required
                type="email"
                placeholder="Email address"
                value={authForm.email}
                onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })}
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm"
              />
              <input
                required
                type="password"
                placeholder="Password (min 6 chars)"
                value={authForm.password}
                onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
                className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm"
              />
              <button
                type="submit"
                className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-sm font-semibold"
              >
                {authMode === 'login' ? 'Sign In' : 'Register & Continue'}
              </button>
            </form>

            <p className="text-xs text-center text-slate-400 mt-4">
              {authMode === 'login' ? "Don't have an account? " : 'Already have an account? '}
              <button
                type="button"
                onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
                className="text-indigo-400 font-semibold hover:underline"
              >
                {authMode === 'login' ? 'Register' : 'Sign In'}
              </button>
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
''')

write_file(FRONTEND, "src/main.jsx", '''import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.jsx';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
''')

# --- 3. ROOT README & CLEANUP ---
write_file(ROOT, "README.md", """# EventPass — Full-Stack Event Ticket Booking System

Built with **FastAPI**, **MongoDB Atlas**, **Pytest (TDD)**, and **React + Vite + Tailwind CSS**.

## Key Features
- **JWT Authentication & RBAC**: Secure bcrypt password hashing and role-based permissions (`USER` vs `ADMIN`).
- **Event Discovery & Search**: Real-time filtering by keyword, category, and city.
- **Atomic Seat Reservation**: Uses MongoDB `find_one_and_update` (`available_seats >= seats_booked`) to prevent race-condition overselling and restores inventory on cancellation.
- **Admin Studio**: Publish/delete events and track live bookings and revenue.

## Quick Start
### 1. Backend
```bash
cd backend
venv\\Scripts\\activate
python seed.py
uvicorn app.main:app --reload
