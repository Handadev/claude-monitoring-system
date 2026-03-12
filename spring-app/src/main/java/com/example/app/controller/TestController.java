    @GetMapping("/error")
    public String error() {
        // This endpoint is for testing error handling in development/test environments only
        // In production, this should return a controlled error response
        return "Error simulation endpoint - not available in production";
    }