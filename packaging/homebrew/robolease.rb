class Robolease < Formula
  include Language::Python::Virtualenv

  desc "Lease simulators and devices to agents, scripts, and people"
  homepage "https://github.com/AJschoons/robolease"
  url "https://github.com/AJschoons/robolease/archive/refs/tags/v0.1.0.tar.gz"
  # The tag's tarball does not exist until the tag is pushed; its sha256 is filled in then.
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"
  license "MIT"

  depends_on "python@3.13"

  # The build backend pyproject.toml names.
  resource "setuptools" do
    url "https://files.pythonhosted.org/packages/4f/db/cfac1baf10650ab4d1c111714410d2fbb77ac5a616db26775db562c8fab2/setuptools-82.0.1.tar.gz"
    sha256 "7d872682c5d01cfde07da7bccc7b65469d3dca203318515ada1de5eda35efbf9"
  end

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/robolease --version")
    assert_match "RoboLease usage rules", shell_output("#{bin}/robolease rules")
    (testpath/"pool.json").write <<~JSON
      {"schema": 1, "default_runtime": "iOS 27.2", "devices": []}
    JSON
    assert_match "No pool device found", shell_output("#{bin}/robolease status --spec #{testpath}/pool.json", 4)
  end
end
