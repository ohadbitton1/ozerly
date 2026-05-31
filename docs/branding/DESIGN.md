---
name: Lively Intelligence
colors:
  surface: '#f4fafc'
  surface-dim: '#d5dbdd'
  surface-bright: '#f4fafc'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#eff5f6'
  surface-container: '#e9eff0'
  surface-container-high: '#e3e9eb'
  surface-container-highest: '#dde3e5'
  on-surface: '#161d1e'
  on-surface-variant: '#3c494c'
  inverse-surface: '#2b3133'
  inverse-on-surface: '#ecf2f3'
  outline: '#6c797c'
  outline-variant: '#bbc9cc'
  surface-tint: '#006876'
  primary: '#006876'
  on-primary: '#ffffff'
  primary-container: '#00bcd4'
  on-primary-container: '#004650'
  inverse-primary: '#44d8f1'
  secondary: '#536600'
  on-secondary: '#ffffff'
  secondary-container: '#cdf14c'
  on-secondary-container: '#586c00'
  tertiary: '#8f4e00'
  on-tertiary: '#ffffff'
  tertiary-container: '#f19640'
  on-tertiary-container: '#633400'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#a1efff'
  primary-fixed-dim: '#44d8f1'
  on-primary-fixed: '#001f25'
  on-primary-fixed-variant: '#004e59'
  secondary-fixed: '#cdf14c'
  secondary-fixed-dim: '#b2d430'
  on-secondary-fixed: '#171e00'
  on-secondary-fixed-variant: '#3e4c00'
  tertiary-fixed: '#ffdcc2'
  tertiary-fixed-dim: '#ffb77b'
  on-tertiary-fixed: '#2e1500'
  on-tertiary-fixed-variant: '#6d3a00'
  background: '#f4fafc'
  on-background: '#161d1e'
  surface-variant: '#dde3e5'
typography:
  display-lg:
    fontFamily: Manrope
    fontSize: 48px
    fontWeight: '800'
    lineHeight: 56px
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Manrope
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-lg-mobile:
    fontFamily: Manrope
    fontSize: 28px
    fontWeight: '700'
    lineHeight: 36px
  headline-md:
    fontFamily: Manrope
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  body-lg:
    fontFamily: Manrope
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
  body-md:
    fontFamily: Manrope
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  label-md:
    fontFamily: Manrope
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
    letterSpacing: 0.01em
  label-sm:
    fontFamily: Manrope
    fontSize: 12px
    fontWeight: '700'
    lineHeight: 16px
rounded:
  sm: 0.5rem
  DEFAULT: 1rem
  md: 1.5rem
  lg: 2rem
  xl: 3rem
  full: 9999px
spacing:
  base: 8px
  xs: 4px
  sm: 12px
  md: 24px
  lg: 40px
  xl: 64px
  gutter: 16px
  margin-mobile: 20px
  margin-desktop: 120px
---

## Brand & Style
The design system is anchored in a personality that is approachable, energetic, and hyper-clear. It avoids the cold, clinical nature of traditional AI by leaning into a **Modern Tactile** aesthetic. This style combines the clarity of minimalism with soft, physical-inspired geometry.

The target audience is tech-savvy, youthful users who value speed and "vibes" as much as utility. The UI should feel like a breathing, responsive entity rather than a static tool. Visuals are driven by high-contrast intersections between the bright aqua and deep charcoal, softened by the expansive use of generous curves. The emotional response should be one of optimism and effortless assistance.

## Colors
This design system utilizes a high-vibrancy palette balanced by a neutral, soft-cream foundation. 

- **Primary (Bright Aqua):** The voice of the system. Used for primary actions, active states, and brand-critical elements.
- **Secondary (Lime Green):** Used sparingly as a "success" or "actionable cue" color. It draws the eye to progress bars, new message pips, or innovative features.
- **Accent (Peach):** Reserved for micro-interactions and "human" moments—such as a heart reaction, a soft hover state, or notification dots.
- **Surface (Soft Cream):** The primary container color. It provides a warmer, more inviting alternative to pure white, reducing eye strain during long chat sessions.
- **Text (Charcoal):** Applied with varying opacity to maintain hierarchy while ensuring AAA accessibility against the light backgrounds.

## Typography
The system uses **Manrope** exclusively to maintain a modern, geometric, yet highly legible appearance. The scale is built on high contrast, using heavy weights (ExtraBold 800) for displays to inject personality, while maintaining a clean Regular (400) weight for long-form assistant responses.

To ensure readability on mobile, headlines scale down while maintaining their tight letter-spacing. Use the "Label" styles for metadata, button text, and small UI hints to distinguish functional text from conversational content.

## Layout & Spacing
The design system employs a **Fluid Grid** model with generous safe areas to reinforce the feeling of "freshness" and breathing room. 

- **Desktop:** 12-column grid with 24px gutters. Content is often centered in a max-width container (1200px) to keep information density low.
- **Mobile:** 4-column grid with 16px gutters and 20px side margins. 
- **Rhythm:** All margins and paddings must be multiples of the 8px base unit. Component internal padding should favor the "md" (24px) unit to match the large corner radii of the containers.

## Elevation & Depth
Depth is signaled through **Tonal Layering** and extremely soft, diffused shadows. 

1.  **Level 0 (Floor):** The pure white background (#FFFFFF).
2.  **Level 1 (Cards):** Soft Cream surfaces (#F3F9F9) with no shadow, but a 1px solid stroke in a slightly darker cream or very low-opacity Charcoal (5%).
3.  **Level 2 (Active Elements):** Elevated components like primary buttons or active chat bubbles use an "Ambient Glow"—a shadow tinted with the Primary Aqua color at 10% opacity, with a high blur radius (20px-30px).

Avoid harsh black shadows. The goal is to make elements feel like they are floating gently on a bed of air, reinforcing the "youthful and lively" style.

## Shapes
The defining characteristic of this design system is its **Large (20px) Roundedness**. This radius is applied to all primary containers, cards, and input fields.

- **Standard Radius:** 20px (1.25rem) for cards and large panels.
- **Component Radius:** Buttons and chips should be fully "Pill-shaped" (999px) to provide a friendly, organic contrast against the structured cards.
- **Interactive States:** On hover, a "squishy" effect can be simulated by increasing the border-radius slightly or using a subtle scale transform (1.02x).

## Components
Consistent implementation of these core components ensures the system remains clear and recognizable.

- **Buttons:** Primary buttons use the Bright Aqua background with white text. They should be pill-shaped with a minimum height of 48px to ensure they are "touch-friendly" and bold.
- **Cards:** Use the Soft Cream surface with 20px corners. Use internal padding of 24px (md) to ensure content doesn't feel cramped near the deep curves.
- **Input Fields:** Search and chat bars should be pill-shaped, using a white background and a subtle Aqua border (2px) when focused. 
- **Chips:** Small, pill-shaped tags using the Secondary Lime Green with Charcoal text. These are perfect for suggested AI prompts or category filters.
- **Chat Bubbles:** The Assistant bubble uses the Soft Cream surface, while the User bubble uses a light tint of the Primary Aqua to distinguish the two voices clearly.
- **Micro-Interactions:** Use the Peach accent for "loading" dots or "typing" indicators, giving the AI a soft, human-like pulse.