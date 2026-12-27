
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useState, useEffect, useRef } from "react";
import "./App.css";

const API_URL = "https://twiggy-genie-baj3.onrender.comhttps://twiggy-genie-baj3.onrender.com";

const DELIVERY_STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];

function formatDate(value) {
  if (!value) return "Not available";

  return new Date(value).toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatToolActivity(tool) {
  const toolNames = {
    search_restaurants: "Searching restaurants",
    get_menu: "Finding delicious dishes",
    add_to_cart: "Adding dish to your cart",
    view_cart: "Checking your cart",
    preview_order: "Preparing order preview",
    track_order: "Tracking your order",
    cancel_order: "Cancelling your order",
  };

  const statusNames = {
    called: "In progress",
    completed: "Completed",
    error: "Failed",
  };

  return {
    name: toolNames[tool.tool] || tool.tool.replaceAll("_", " "),
    status:
      statusNames[tool.status?.toLowerCase()] ||
      tool.status ||
      "Updated",
  };
}

function App() {
  const [token, setToken] = useState(
    localStorage.getItem("twiggy_token") || ""
  );
  const [city, setCity] = useState("");
  const [diet, setDiet] = useState("veg");
  const [trackOrderId, setTrackOrderId] = useState("");
  const [trackedOrder, setTrackedOrder] = useState(null);
  const [trackingLoading, setTrackingLoading] = useState(false);

  const [backendStatus, setBackendStatus] = useState("Checking...");

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hello! I'm Twiggy Genie. 🧞 Tell me what you'd like to eat, and I'll help you find the perfect meal!",
    },
  ]);

  const [message, setMessage] = useState("");

  const [cart, setCart] = useState({
    items: [],
    total_items: 0,
    total_price: 0,
    budget: null,
  });

  const [addingDishId, setAddingDishId] = useState("");
  const [loading, setLoading] = useState(false);
  const [cartLoading, setCartLoading] = useState(false);
  const [toolActivity, setToolActivity] = useState([]);
  const [error, setError] = useState("");

  const [preview, setPreview] = useState(null);
  const [orderLoading, setOrderLoading] = useState(false);
  const [orderResult, setOrderResult] = useState(null);

  const chatEndRef = useRef(null);

  // CREATE USER SESSION
async function createUser() {
  try {
    const response = await fetch(`${API_URL}/api/eval/token`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        diet: diet,
        allergens: [],
        city: city,
      }),
    });

    if (!response.ok) {
      throw new Error("Unable to create user session");
    }

    const data = await response.json();

    localStorage.setItem("twiggy_token", data.token);
    setToken(data.token);
  } catch (err) {
    setError(err.message);
  }
}

  // CHECK BACKEND AND CREATE SESSION IF REQUIRED
  useEffect(() => {
    async function initialize() {
      try {
        const response = await fetch(`${API_URL}/health`);

        if (!response.ok) {
          throw new Error("Backend unavailable");
        }

        setBackendStatus("Connected");

        
      } catch {
        setBackendStatus("Disconnected");
      }
    }

    initialize();
  }, []);

  // LOAD CART FROM DATABASE
  async function loadCart() {
    if (!token) return;

    setCartLoading(true);

    try {
      const response = await fetch(`${API_URL}/api/cart/`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      if (!response.ok) {
        throw new Error("Unable to load cart");
      }

      const data = await response.json();
      setCart(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setCartLoading(false);
    }
  }

  // MANUAL ADD TO CART
  async function addToCart(dish) {
    if (!dish?.dish_id || !token) return;

    setAddingDishId(dish.dish_id);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/cart/add/${encodeURIComponent(
          dish.dish_id
        )}?quantity=1`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to add dish");
      }

      setCart(data.cart);
      setPreview(null);
      setOrderResult(null);

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `🛒 ${dish.dish_name} added to your cart!`,
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setAddingDishId("");
    }
  }

  // LOAD CART WHEN SESSION IS READY
  useEffect(() => {
    if (token) {
      loadCart();
    }
  }, [token]);

  // SCROLL TO LATEST CHAT MESSAGE
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages]);

  // SEND MESSAGE TO AI GENIE
  async function sendMessage(event) {
    event.preventDefault();

    const userMessage = message.trim();

    if (!userMessage || !token || loading) return;

    setMessages((previous) => [
      ...previous,
      {
        role: "user",
        content: userMessage,
      },
    ]);

    setMessage("");
    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: userMessage,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Genie could not process your request"
        );
      }

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: data.response,
          dishOptions: data.dish_options || [],
        },
      ]);

      setToolActivity(data.tool_activity || []);

      setPreview(null);
      setOrderResult(null);

      await loadCart();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  // UPDATE CART QUANTITY
  async function updateQuantity(dishId, quantity) {
    if (quantity < 1) {
      await removeDish(dishId);
      return;
    }

    try {
      const response = await fetch(
        `${API_URL}/api/cart/update/${encodeURIComponent(
          dishId
        )}?quantity=${quantity}`,
        {
          method: "PUT",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to update quantity");
      }

      setCart(data.cart);
      setPreview(null);
      setOrderResult(null);
    } catch (err) {
      setError(err.message);
    }
  }

  // REMOVE DISH
  async function removeDish(dishId) {
    try {
      const response = await fetch(
        `${API_URL}/api/cart/remove/${encodeURIComponent(dishId)}`,
        {
          method: "DELETE",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to remove dish");
      }

      setCart(data.cart);
      setPreview(null);
      setOrderResult(null);
    } catch (err) {
      setError(err.message);
    }
  }

  // CLEAR CART
  async function clearCart() {
    if (!window.confirm("Are you sure you want to clear your cart?")) {
      return;
    }

    try {
      const response = await fetch(`${API_URL}/api/cart/clear`, {
        method: "DELETE",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to clear cart");
      }

      setCart(data.cart);
      setPreview(null);
      setOrderResult(null);
    } catch (err) {
      setError(err.message);
    }
  }

  // CREATE ORDER PREVIEW
  async function previewOrder() {
    if (!token || cart.items.length === 0 || orderLoading) return;

    setOrderLoading(true);
    setError("");
    setOrderResult(null);
    setPreview(null);

    try {
      const response = await fetch(`${API_URL}/api/orders/preview`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to preview order");
      }

      setPreview(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setOrderLoading(false);
    }
  }

  // FETCH ORDER DETAILS
  async function refreshTrackedOrder(orderId) {
    const response = await fetch(
      `${API_URL}/api/orders/track/${encodeURIComponent(orderId)}`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Unable to refresh order");
    }

    setTrackedOrder(data);
    return data;
  }

  // PLACE ORDER AFTER EXPLICIT USER CONFIRMATION
  async function placeOrder(confirmHighValue = false) {
    if (!preview || !token || orderLoading) return;

    setOrderLoading(true);
    setError("");

    try {
      const params = new URLSearchParams({
        confirmation_id: preview.confirmation_id,
        confirm_high_value: String(confirmHighValue),
      });

      const response = await fetch(
        `${API_URL}/api/orders/place?${params.toString()}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to place order");
      }

      setOrderResult(data);
      setPreview(null);
      setTrackOrderId(String(data.order_id));

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: `Your order has been placed successfully! 🎉 Order ID: ${data.order_id}. Estimated delivery: ${data.estimated_delivery_minutes} minutes.`,
        },
      ]);

      await refreshTrackedOrder(data.order_id);
      await loadCart();
    } catch (err) {
      setError(err.message);
    } finally {
      setOrderLoading(false);
    }
  }

  // TRACK AN ORDER
  async function trackOrder(event) {
    event.preventDefault();

    if (!trackOrderId.trim() || !token) return;

    setTrackingLoading(true);
    setError("");
    setTrackedOrder(null);

    try {
      await refreshTrackedOrder(trackOrderId.trim());
    } catch (err) {
      setError(err.message);
    } finally {
      setTrackingLoading(false);
    }
  }

  // ADVANCE ORDER LIFECYCLE FOR DEMO
  async function advanceOrderLifecycle() {
    if (!trackedOrder || !token || trackingLoading) return;

    setTrackingLoading(true);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/orders/simulate/${trackedOrder.order_id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to advance delivery status");
      }

      await refreshTrackedOrder(trackedOrder.order_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setTrackingLoading(false);
    }
  }

  // CANCEL AN ORDER
  async function cancelOrder() {
    if (!trackedOrder || !token) return;

    if (!window.confirm("Are you sure you want to cancel this order?")) {
      return;
    }

    setTrackingLoading(true);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/orders/cancel/${encodeURIComponent(
          trackedOrder.order_id
        )}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to cancel order");
      }

      await refreshTrackedOrder(trackedOrder.order_id);
    } catch (err) {
      setError(err.message);
    } finally {
      setTrackingLoading(false);
    }
  }

  const isHighValue =
    preview && Number(preview.total_amount) > 2000;

  const currentStep = trackedOrder
    ? DELIVERY_STEPS.indexOf(trackedOrder.status)
    : -1;

  const canAdvanceOrder =
    trackedOrder &&
    DELIVERY_STEPS.includes(trackedOrder.status) &&
    trackedOrder.status !== "DELIVERED";

  return (
    <div className="app">
      
      {/* NAVIGATION */}
      <header className="navbar">
        <div className="logo">
          🌿 Twiggy<span>Genie</span>
        </div>

        <nav>
          <a href="#home">Home</a>
          <a href="#genie">AI Genie</a>
          <a href="#cart">My Cart</a>
          <a href="#tracking">Track Order</a>
        </nav>

        <a href="#cart" className="cart-button">
          🛒 Cart ({cart.total_items || 0})
        </a>
      </header>

      <main>
        {/* BACKEND STATUS */}
        <div className="backend-status">
          Backend: {backendStatus}
        </div>

        {/* HERO */}
        <section className="hero" id="home">
          <div className="hero-content">
            <p className="eyebrow">YOUR FOOD, YOUR WAY</p>

            <h1>
              Cravings meet
              <br />
              <span>Intelligence.</span>
            </h1>

            <p className="hero-description">
              Discover delicious food and let your AI Genie
              find the perfect meal for you.
            </p>

            <a href="#genie" className="explore-button">
              Talk to Genie →
            </a>
          </div>

          <div className="hero-illustration">🧞</div>
        </section>

        {/* POPULAR FOOD SHOWCASE */}
        <section className="food-showcase">
          <div className="section-heading">
            <p className="eyebrow">A LITTLE FOOD INSPIRATION</p>
            <h2>What are you craving today? 🍽️</h2>
            <p>
              Explore delicious favourites and let Genie help you find them.
            </p>
          </div>

          <div className="food-grid">
            <div className="food-card">
              <img
                src="https://images.unsplash.com/photo-1666190092689-e3968aa0c32c?w=600"
                alt="Delicious chicken biryani"
              />
              <div className="food-card-info">
                <h3>🍛 Biryani</h3>
                <p>Rich flavours, irresistible aromas.</p>
              </div>
            </div>

            <div className="food-card">
              <img
                src="https://images.unsplash.com/photo-1513104890138-7c749659a591?w=600"
                alt="Fresh pizza"
              />
              <div className="food-card-info">
                <h3>🍕 Pizza</h3>
                <p>Cheesy happiness in every slice.</p>
              </div>
            </div>

            <div className="food-card">
              <img
                src="https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=600"
                alt="Juicy burger"
              />
              <div className="food-card-info">
                <h3>🍔 Burgers</h3>
                <p>Big bites, bigger happiness.</p>
              </div>
            </div>

            <div className="food-card">
              <img
                src="https://images.unsplash.com/photo-1589301760014-d929f3979dbc?w=600"
                alt="South Indian dosa"
              />
              <div className="food-card-info">
                <h3>🥞 South Indian</h3>
                <p>Crispy, comforting favourites.</p>
              </div>
            </div>

            <div className="food-card">
              <img
                src="https://images.unsplash.com/photo-1488477181946-6428a0291777?w=600"
                alt="Delicious dessert"
              />
              <div className="food-card-info">
                <h3>🍰 Desserts</h3>
                <p>A sweet ending to every meal.</p>
              </div>
            </div>
          </div>
        </section>
        {!token && (
        <div className="preferences-section">
        <h2>Welcome to Twiggy Genie 🧞</h2>
       <p>Choose your location and food preference to get started.</p>

       <label>Select City</label>
      <select value={city} onChange={(e) => setCity(e.target.value)}>
      <option value="">Choose your city</option>
      <option value="Bengaluru">Bengaluru</option>
      <option value="Chennai">Chennai</option>
      <option value="Delhi">Delhi</option>
      <option value="Hyderabad">Hyderabad</option>
      <option value="Mumbai">Mumbai</option>
      <option value="Pune">Pune</option>
    </select>

    <label>Food Preference</label>
    <select value={diet} onChange={(e) => setDiet(e.target.value)}>
      <option value="veg">Vegetarian</option>
      <option value="nonveg">Non-Vegetarian</option>
    </select>

    <button onClick={createUser} disabled={!city}>
      Start Exploring
    </button>
  </div>
)}

        {/* AI CHAT */}
        {token && (
        <section className="genie-section" id="genie">
          <div className="section-heading">
            <p className="eyebrow">YOUR AI FOOD ASSISTANT</p>
            <h2>Meet Twiggy Genie</h2>
            <p>
              Tell Genie what you are craving.
              Your food preferences are used when finding meals.
            </p>
          </div>

          <div className="chat-container">
            <div className="chat-messages">
              {messages.map((item, index) => (
                <div
                  key={index}
                  className={`chat-message ${item.role}`}
                >
                  <strong>
                    {item.role === "user" ? "You" : "🧞 Genie"}
                  </strong>

                  <div className="markdown-content">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={{
                        a: ({ href, children, ...props }) => (
                          <a
                            href={
                              href?.startsWith("/api/menu/")
                                ? `${API_URL}${href}`
                                : href
                            }
                            target="_blank"
                            rel="noreferrer"
                            {...props}
                          >
                            {children}
                          </a>
                        ),
                      }}
                    >
                      {item.content}
                    </ReactMarkdown>
                  </div>
                  
                  {/* MANUAL ADD TO CART BUTTONS */}
                  {item.dishOptions?.length > 0 && (
                    <div className="recommended-dishes">
                      {item.dishOptions.map((dish) => (
                        <div
                          className="recommended-dish-card"
                          key={dish.dish_id}
                        >
                          <div>
                            <strong>{dish.dish_name}</strong>
                            <p>
                              ₹{dish.price} | ⭐ {dish.rating}
                            </p>
                          </div>

                          <button
                            onClick={() => addToCart(dish)}
                            disabled={
                              addingDishId === dish.dish_id
                            }
                          >
                            {addingDishId === dish.dish_id
                              ? "Adding..."
                              : "🛒 Add to Cart"}
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}

              {/* LOADING INDICATOR */}
              {loading && (
                <div className="chat-message assistant">
                  <strong>🧞 Genie</strong>
                  <p>Thinking and finding the best options...</p>
                </div>
              )}

              <div ref={chatEndRef} />
            </div>

            {/* CHAT INPUT */}
            <form
              className="chat-input-area"
              onSubmit={sendMessage}
            >
              <input
                type="text"
                placeholder="Example: Find spicy vegetarian food under ₹300"
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                disabled={!token || loading}
              />

              <button
                type="submit"
                disabled={!token || loading || !message.trim()}
              >
                {loading ? "Sending..." : "Send"}
              </button>
            </form>
          </div>

          {/* GENIE ACTIVITY - SINGLE COPY ONLY */}
          {toolActivity.length > 0 && (
            <div className="tool-activity">
              <h3>✨ Genie's activity</h3>

              {toolActivity
                .filter(
                  (tool) =>
                    tool.status?.toLowerCase() === "completed"
                )
                .map((tool, index) => {
                  const activity = formatToolActivity(tool);

                  return (
                    <div className="tool-item" key={index}>
                      <div>
                        <strong>{activity.name}</strong>
                        <small>{activity.status}</small>
                      </div>

                      <span className="activity-completed">
                        ✓
                      </span>
                    </div>
                  );
                })}
            </div>
          )}
        </section>
        )}
        {/* LIVE CART */}
        {token && (
        <section className="menu-section" id="cart">
          <div className="section-heading">
            <p className="eyebrow">YOUR FOOD SELECTION</p>
            <h2>My Live Cart 🛒</h2>
          </div>

          {cartLoading && <p>Loading your cart...</p>}

          {!cartLoading && cart.items?.length === 0 && (
            <div className="cart-empty">
              <div>🛒</div>
              <h3>Your cart is empty</h3>
              <p>
                Ask Genie to find delicious food and add
                your favourite dishes.
              </p>
            </div>
          )}

          {cart.items?.length > 0 && (
            <div className="cart-container">
              {cart.items.map((item) => (
                <article
                  className="cart-item"
                  key={item.dish_id}
                >
                  <div className="cart-item-details">
                    <h3>{item.dish_name}</h3>
                    <p>{item.restaurant_name || "Restaurant"}</p>
                    <strong>₹{item.price}</strong>
                    <p>Subtotal: ₹{item.subtotal}</p>
                  </div>

                  <div className="cart-controls">
                    <button
                      onClick={() =>
                        updateQuantity(
                          item.dish_id,
                          item.quantity - 1
                        )
                      }
                    >
                      −
                    </button>

                    <span>{item.quantity}</span>

                    <button
                      onClick={() =>
                        updateQuantity(
                          item.dish_id,
                          item.quantity + 1
                        )
                      }
                    >
                      +
                    </button>
                  </div>

                  <button
                    className="remove-button"
                    onClick={() => removeDish(item.dish_id)}
                  >
                    Remove
                  </button>
                </article>
              ))}

              <div className="cart-total">
                <p>Total quantity: {cart.total_items}</p>
                {cart.budget != null && (
                 <p>Budget: ₹{cart.budget}</p>
                 )}
                <h2>Total: ₹{cart.total_price}</h2>

                <button
                  className="clear-cart-button"
                  onClick={clearCart}
                >
                  Clear Cart
                </button>

                <button
                  className="explore-button"
                  onClick={previewOrder}
                  disabled={orderLoading || cartLoading}
                >
                  {orderLoading ? "Please wait..." : "Preview Order"}
                </button>
              </div>
            </div>
          )}

          {/* ORDER PREVIEW */}
          {preview && (
            <div className="order-preview">
              <h2>Review Your Order 📋</h2>

              <p>
                Please check your items and total before
                confirming your order.
              </p>

              <p>
                <strong>Order reference:</strong> {preview.order_id}
              </p>

              {preview.items?.map((item, index) => (
                <div
                  className="order-preview-item"
                  key={`${item.dish_id}-${index}`}
                >
                  <span>
                    {item.dish_name} × {item.quantity}
                  </span>

                  <strong>₹{item.subtotal}</strong>
                </div>
              ))}

              <div className="order-preview-total">
                <h3>Total: ₹{preview.total_amount}</h3>
                {preview.budget != null && (
                <p>Budget: ₹{preview.budget}</p>
                 )}
                <p>Restaurants involved: {preview.restaurant_count}</p>
              </div>

              {/* ETA PREVIEW */}
              <div className="eta-card">
                <h3>🚴 Estimated Delivery</h3>

                <p>
                  <strong>
                    Approximately {preview.estimated_delivery_minutes} minutes
                  </strong>
                </p>

                <p>
                  Expected by: {formatDate(preview.estimated_delivery_at)}
                </p>

                <small>
                  {preview.eta_method === "distance_based"
                    ? "Calculated using restaurant-to-customer distance."
                    : "Approximate fallback estimate; customer coordinates are not saved."}
                </small>
              </div>

              {isHighValue && (
                <div className="high-value-warning">
                  <strong>Additional confirmation required</strong>
                  <p>
                    Your order exceeds ₹2,000. Please review
                    the total carefully before confirming.
                  </p>
                </div>
              )}

              <div className="order-actions">
                <button
                  onClick={() => setPreview(null)}
                  disabled={orderLoading}
                >
                  Cancel Preview
                </button>

                <button
                  onClick={() => placeOrder(Boolean(isHighValue))}
                  disabled={orderLoading}
                >
                  {orderLoading
                    ? "Placing order..."
                    : isHighValue
                      ? "Confirm High-Value Order"
                      : "Confirm and Place Order"}
                </button>
              </div>
            </div>
          )}

          {/* SUCCESSFUL ORDER */}
          {orderResult && (
            <div className="order-success">
              <h2>🎉 Order Placed Successfully!</h2>

              <p>
                <strong>Order ID:</strong> {orderResult.order_id}
              </p>

              <p>
                <strong>Status:</strong> {orderResult.status}
              </p>

              <p>
                <strong>Total:</strong> ₹{orderResult.total_amount}
              </p>

              <p>
                <strong>Estimated delivery:</strong>{" "}
                {orderResult.estimated_delivery_minutes} minutes
              </p>

              <p>
                <strong>Expected by:</strong>{" "}
                {formatDate(orderResult.estimated_delivery_at)}
              </p>

              <button
                onClick={() => {
                  document.getElementById("tracking")?.scrollIntoView({
                    behavior: "smooth",
                  });
                }}
              >
                Track This Order
              </button>
            </div>
          )}
        </section>
        )}

        {/* ORDER TRACKING */}
        {token && (
        <section className="tracking-section" id="tracking">
          <div className="section-heading">
            <p className="eyebrow">YOUR ORDER JOURNEY</p>
            <h2>Track Your Order 📦</h2>
            <p>Enter your order ID to check its latest status.</p>
          </div>

          <form className="tracking-form" onSubmit={trackOrder}>
            <input
              type="text"
              placeholder="Enter your order ID"
              value={trackOrderId}
              onChange={(event) => setTrackOrderId(event.target.value)}
            />

            <button
              type="submit"
              disabled={trackingLoading || !token}
            >
              {trackingLoading ? "Tracking..." : "Track Order"}
            </button>
          </form>

          {trackedOrder && (
            <div className="tracked-order">
              <h3>Order Details</h3>

              <p>
                <strong>Order ID:</strong> {trackedOrder.order_id}
              </p>

              <p>
                <strong>Status:</strong> {trackedOrder.status}
              </p>

              <p>
                <strong>Total:</strong> ₹{trackedOrder.total_amount}
              </p>

              <div className="eta-card">
                <h3>🚴 Delivery Estimate</h3>

                <p>
                  {trackedOrder.estimated_delivery_minutes
                    ? `Approximately ${trackedOrder.estimated_delivery_minutes} minutes`
                    : "Estimate unavailable"}
                </p>

                <p>
                  Expected by: {formatDate(trackedOrder.estimated_delivery_at)}
                </p>
              </div>

              {/* DELIVERY PROGRESS */}
              <div className="delivery-progress">
                <h3>Delivery Progress</h3>

                {trackedOrder.status === "CANCELLED" ? (
                  <p className="delivery-cancelled">
                    ❌ This order has been cancelled.
                  </p>
                ) : (
                  <div className="delivery-steps">
                    {DELIVERY_STEPS.map((step, index) => {
                      const completed = index <= currentStep;

                      return (
                        <div
                          key={step}
                          className={`delivery-step ${
                            completed ? "completed" : ""
                          }`}
                        >
                          <div className="step-circle">
                            {completed ? "✓" : index + 1}
                          </div>

                          <span>{step.replaceAll("_", " ")}</span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* LIFECYCLE TIMESTAMPS */}
              <div className="lifecycle-times">
                <p>Placed: {formatDate(trackedOrder.placed_at)}</p>
                <p>Accepted: {formatDate(trackedOrder.accepted_at)}</p>
                <p>Preparing: {formatDate(trackedOrder.preparing_at)}</p>
                <p>
                  Out for delivery:{" "}
                  {formatDate(trackedOrder.out_for_delivery_at)}
                </p>
                <p>Delivered: {formatDate(trackedOrder.delivered_at)}</p>
              </div>

              {/* DEMO SIMULATOR */}
              {canAdvanceOrder && (
                <button
                  className="explore-button"
                  onClick={advanceOrderLifecycle}
                  disabled={trackingLoading}
                >
                  {trackingLoading
                    ? "Updating..."
                    : "Simulate Next Delivery Stage"}
                </button>
              )}

              {trackedOrder.status === "DELIVERED" && (
                <p>
                  🎉 Your food has been delivered. Enjoy your meal!
                </p>
              )}

              {trackedOrder.status === "PLACED" && (
                <button
                  onClick={cancelOrder}
                  disabled={trackingLoading}
                  className="remove-button"
                >
                  Cancel Order
                </button>
              )}

              <h3>Ordered Items</h3>

              {trackedOrder.items?.map((item, index) => (
                <p key={index}>
                  {item.dish_name} × {item.quantity}
                </p>
              ))}
            </div>
          )}
        </section>
        )}

        {/* ERROR MESSAGE */}
        {error && (
          <div className="error-message">
            {error}
            <button onClick={() => setError("")}>×</button>
          </div>
        )}
      </main>

      {/* FOOTER */}
      <footer>
        <p>
          🌿 Twiggy Genie · Food ordering, made intelligent.
        </p>
      </footer>
    </div>
  );
}

export default App;
