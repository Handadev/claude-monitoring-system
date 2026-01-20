    @GetMapping("/error")
    public String error() {
        // This endpoint is for testing purposes only
        // In production, this should return a controlled error response
        return "Error simulation endpoint - should not be used in production";
    }