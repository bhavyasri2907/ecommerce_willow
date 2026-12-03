import { Navigate, Route, Routes } from 'react-router-dom';
import MainLayout from '../components/layout/MainLayout.jsx';
import Home from '../pages/Home.jsx';
import CollectionPage from '../pages/CollectionPage.jsx';
import ProductDetails from '../pages/ProductDetails.jsx';
import Wishlist from '../pages/Wishlist.jsx';
import Account from '../pages/Account.jsx';
import AccountOverview from '../features/account/components/AccountOverview.jsx';
import MyReviews from '../features/account/components/MyReviews.jsx';
import MyTryOns from '../features/account/components/MyTryOns.jsx';
import Profile from '../features/account/components/Profile.jsx';
import StorePage from '../pages/StorePage.jsx';
import Cart from '../pages/Cart.jsx';
import Checkout from '../pages/Checkout.jsx';
import OrderPlaced from '../pages/OrderPlaced.jsx';
import MyOrders from '../features/account/components/MyOrders.jsx';
import OrderDetail from '../features/account/components/OrderDetail.jsx';
import Addresses from '../features/account/components/Addresses.jsx';
import Auth from '../pages/Auth.jsx';
import RequireAuth from '../features/auth/components/RequireAuth.jsx';

export default function AppRoutes() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<Home />} />
        <Route path="/product/:id" element={<ProductDetails />} />
        <Route path="/wishlist" element={<Wishlist />} />
        <Route path="/account" element={<RequireAuth><Account /></RequireAuth>}>
          <Route index element={<AccountOverview />} />
          <Route path="orders" element={<MyOrders />} />
          <Route path="orders/:orderNumber" element={<OrderDetail />} />
          <Route path="addresses" element={<Addresses />} />
          <Route path="reviews" element={<MyReviews />} />
          <Route path="tryons" element={<MyTryOns />} />
          <Route path="profile" element={<Profile />} />
          <Route path="*" element={<Navigate to="/account" replace />} />
        </Route>
        <Route path="/store/:storeId" element={<StorePage />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/checkout" element={<RequireAuth><Checkout /></RequireAuth>} />
        <Route path="/order-placed" element={<RequireAuth><OrderPlaced /></RequireAuth>} />
        <Route path="/login" element={<Auth key="login" mode="login" />} />
        <Route path="/signup" element={<Auth key="signup" mode="signup" />} />
        {/* Collection pages (/men, /sale, ...) come from the database; fixed routes above win. */}
        <Route path="/:slug" element={<CollectionPage />} />
      </Route>
    </Routes>
  );
}
